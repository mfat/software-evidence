"""Offline GitHub refresh tests. Nothing in this module talks to the network."""
import io
import unittest
from copy import deepcopy
from unittest.mock import patch
from urllib.error import HTTPError

from portal.refresh import github, refresh


REPO = 'example/project'
PIN, MAIN, NEW, BLOB, OTHER = [c * 40 for c in 'abcde']
DATA = {
    'schema': 1,
    'projects': {'app': {'repo': REPO, 'tag': 'v1', 'commit': PIN}},
    'entries': [{
        'project': 'app',
        'sources': [{'path': 'app.py', 'blob': BLOB}, {'path': 'test.py', 'blob': OTHER}],
        'history': [{'kind': 'issue', 'id': 1}, {'kind': 'issue', 'id': 1}],
    }],
}


def blob(path, sha):
    return {'path': path, 'type': 'blob', 'mode': '100644', 'sha': sha}


def advisory(number):
    return {'state': 'published', 'ghsa_id': f'GHSA-qwer-zxcv-{number:04d}',
            'published_at': '2026-01-02T00:00:00Z', 'description': 'private example'}


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.responses = {
            '': {'full_name': REPO, 'private': False, 'default_branch': 'trunk'},
            'git/ref/tags/v1': {'object': {'type': 'tag', 'sha': 'f' * 40}},
            'git/tags/' + 'f' * 40: {'object': {'type': 'commit', 'sha': PIN}},
            'git/ref/tags/v2': {'object': {'type': 'commit', 'sha': NEW}},
            'releases/latest': {'tag_name': 'v2'},
            'branches/trunk': {'commit': {'sha': MAIN}},
            f'git/trees/{PIN}?recursive=1': {
                'truncated': False,
                'tree': [blob('app.py', BLOB), blob('test.py', OTHER), blob('readme', OTHER)]},
            f'git/trees/{MAIN}?recursive=1': {'truncated': False, 'tree': [blob('app.py', NEW)]},
            'issues/1': {'state': 'closed', 'body': 'private example'},
        }
        self.advisories = [[advisory(1),
                            {'state': 'draft', 'ghsa_id': 'GHSA-secr-et00-0000'},
                            {'state': 'closed'}]]

    def get(self, repo, endpoint):
        self.assertEqual(repo, REPO)
        self.calls.append(endpoint)
        if endpoint.startswith('security-advisories?'):
            self.assertIn('state=published', endpoint)
            page = self.advisories.pop(0)
            if isinstance(page, Exception):
                raise page
            return page
        return self.responses[endpoint]

    def test_pinned_release_and_live_state_separate(self):
        before = deepcopy(DATA)
        result = refresh(DATA, self.get)['app']
        self.assertEqual(DATA, before)
        self.assertEqual(result['latest_sha'], NEW)
        self.assertEqual(result['latest_tag'], 'v2')
        self.assertEqual(result['main_sha'], MAIN)
        self.assertEqual(result['default_branch'], 'trunk')
        self.assertEqual(result['release_files'], {'app.py': BLOB, 'test.py': OTHER})
        self.assertEqual(result['main_files'], {'app.py': NEW, 'test.py': None})
        self.assertEqual(result['issues'], {'1': 'closed'})
        self.assertEqual(self.calls.count('issues/1'), 1)
        self.assertEqual(result['advisories'], ['GHSA-qwer-zxcv-0001'])
        self.assertNotIn('private example', repr(result))
        self.assertNotIn('secr-et00', repr(result))

    def test_reuse_release_tree_and_empty_advisory_list(self):
        self.responses['branches/trunk']['commit']['sha'] = PIN
        self.responses['releases/latest']['tag_name'] = 'v1'
        self.advisories = [[]]
        result = refresh(DATA, self.get)['app']
        self.assertEqual(result['main_files'], result['release_files'])
        self.assertEqual(self.calls.count('git/ref/tags/v1'), 1)
        self.assertEqual(self.calls.count(f'git/trees/{PIN}?recursive=1'), 1)
        self.assertEqual(result['advisories'], [])

    def test_metadata_failures_are_atomic(self):
        for endpoint, invalid in (
            ('', {'private': True, 'default_branch': 'trunk', 'full_name': REPO}),
            ('git/ref/tags/v1', {'object': {'type': 'commit', 'sha': MAIN}}),
            ('git/ref/tags/v1', {'object': {'type': 'tag', 'sha': '../bad'}}),
            ('releases/latest', {'tag_name': '../trick'}),
            ('issues/1', {'state': 'unknown state'}),
            (f'git/trees/{PIN}?recursive=1', {'truncated': False, 'tree': [blob('app.py', NEW)]}),
            (f'git/trees/{MAIN}?recursive=1', {'truncated': True, 'tree': []}),
            (f'git/trees/{PIN}?recursive=1', {'truncated': False, 'tree': [
                dict(blob('app.py', BLOB), mode='120000'), blob('test.py', OTHER)]}),
        ):
            with self.subTest(endpoint=endpoint), patch.dict(self.responses, {endpoint: invalid}):
                with self.assertRaises(ValueError):
                    refresh(DATA, self.get)

    def test_no_private_or_partial_advisories(self):
        for pages in ([OSError()], [[advisory(i) for i in range(100)], OSError()],
                      [[dict(advisory(1), ghsa_id='untrusted')]], [{'bad': 'shape'}]):
            self.advisories = pages
            self.assertIsNone(refresh(DATA, self.get)['app']['advisories'])
        self.advisories = [[advisory(i) for i in range(100)], [advisory(100)]]
        self.assertEqual(len(refresh(DATA, self.get)['app']['advisories']), 101)
        self.assertIn('page=2', self.calls[-1])

    def test_bounded_request_count(self):
        data = deepcopy(DATA)
        data['entries'][0]['history'] = [{'kind': 'issue', 'id': n} for n in range(1, 61)]
        self.responses.update({f'issues/{n}': {'state': 'open'} for n in range(1, 61)})
        with self.assertRaisesRegex(ValueError, 'budget'):
            refresh(data, self.get)
        self.assertEqual(len(self.calls), 48)

    def test_reject_unexpected_routes_before_request(self):
        for repo, endpoint in [('bad/../../project', ''), ('owner/..', ''), (REPO, '/redirect'),
                               (REPO, 'issues/1?token=secret'), (REPO, 'git/ref/tags/../actions')]:
            with self.subTest(repo=repo, endpoint=endpoint):
                with self.assertRaises(ValueError):
                    github(repo, endpoint)

    def test_transport_ignores_ambient_tokens_and_rejects_redirects(self):
        with patch.dict('os.environ', {'GITHUB_TOKEN': 'not-used', 'GH_TOKEN': 'not-used',
                                       'GITHUB_ACTIONS': 'true'}, clear=True), \
                patch('portal.refresh.build_opener') as make:
            make.return_value.open.return_value = io.BytesIO(b'{"state":"open"}')
            self.assertEqual(github(REPO, 'issues/1'), {'state': 'open'})
            call = make.return_value.open.call_args
            request = call.args[0]
            self.assertEqual(request.full_url, f'https://api.github.com/repos/{REPO}/issues/1')
            self.assertFalse(request.has_header('Authorization'))
            self.assertGreater(call.kwargs['timeout'], 0)
            blocker = next(h for h in make.call_args.args if hasattr(h, 'redirect_request'))
            self.assertIsNone(blocker.redirect_request(None, None, 302, '', {}, 'https://example.org'))

    def test_only_explicit_actions_job_token(self):
        for actions, expected in [('false', None), ('true', 'Bearer test-token')]:
            env = {'PORTAL_GITHUB_TOKEN': 'test-token', 'GITHUB_ACTIONS': actions}
            with patch.dict('os.environ', env, clear=True), patch('portal.refresh.build_opener') as make:
                make.return_value.open.return_value = io.BytesIO(b'{}')
                github(REPO, '')
                req = make.return_value.open.call_args.args[0]
                self.assertEqual(req.get_header('Authorization'), expected)
                self.assertNotIn('Authorization', req.headers)
                self.assertNotIn('test-token', req.full_url)

    def test_invalid_header_never_sent_or_echoed(self):
        env = {'GITHUB_ACTIONS': 'true', 'PORTAL_GITHUB_TOKEN': 'test-token\nextra:value'}
        with patch.dict('os.environ', env), patch('portal.refresh.build_opener') as make:
            with self.assertRaisesRegex(ValueError, '^Invalid Actions token format$'):
                github(REPO, '')
            make.assert_not_called()

    def test_retry_only_transient_statuses_with_sanitized_errors(self):
        for status, attempts in [(301, 1), (403, 1), (429, 1), (500, 3), (503, 3)]:
            with self.subTest(status=status), patch('portal.refresh.build_opener') as make, \
                    patch('portal.refresh.sleep') as pause:
                make.return_value.open.side_effect = [
                    HTTPError('private-url', status, 'private-message', {}, io.BytesIO(b'private'))
                    for _ in range(attempts)]
                with self.assertRaisesRegex(ValueError, f'^GitHub HTTP {status} for {REPO}/$'):
                    refresh(DATA)
                self.assertEqual(make.return_value.open.call_count, attempts)
                self.assertEqual(pause.call_count, attempts - 1)

    def test_transient_recovery(self):
        with patch('portal.refresh.build_opener') as make, patch('portal.refresh.sleep') as pause:
            make.return_value.open.side_effect = [
                HTTPError('private', 502, 'private', {}, io.BytesIO()),
                io.BytesIO(b'{"state":"open"}')]
            def get(repo, endpoint):
                return github(repo, endpoint) if endpoint == 'issues/1' else self.get(repo, endpoint)
            self.assertEqual(refresh(DATA, get)['app']['issues'], {'1': 'open'})
            pause.assert_called_once_with(1)


if __name__ == '__main__':
    unittest.main()
