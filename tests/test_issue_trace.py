"""Replay a public issue against a synthetic release history without importing the project."""
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from portal import issue_trace
from portal.core import decode, encode


REPO = 'owner/sample'
OBSERVED = '2026-12-20T10:00:00+00:00'
UI = 'src/ui.py'
WIDGET = 'src/widget.py'
TEST = 'tests/test_ui.py'
OLD = 'def active(n): return n >= 0\n'
NEW = 'def active(n): return n > 0\n'
GUARD = 'raise AssertionError("Do not import target code")\n'


def release(tag, day, **flags):
    return dict(dict(tag_name=tag, id=day, draft=False, prerelease=False,
                     published_at=f'2026-12-{day:02d}T09:00:00Z'), **flags)


@skipUnless(shutil.which('git'), 'Requires Git')
class IssueTrace(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.git('init', '-q', '--template=', '--object-format=sha1')
        self.old = self.commit(1, 'Initial release', {UI: OLD + GUARD, WIDGET: 'limit = 1\n'})
        self.git('tag', 'v1')
        self.fix = self.commit(3, 'Hide idle state\n\nFixes #52.', {
            UI: NEW + GUARD,
            TEST: ('def test_idle():\n    from src.ui import active\n    assert not active(0)\n'
                   'def test_stub():\n    pass\n' + GUARD),
        })
        self.new = self.commit(4, 'Move the helper and change its dependency',
                               {UI: '# Display\n' + NEW + GUARD, WIDGET: 'limit = 2\n'})
        self.git('tag', '-a', 'v2', '-m', 'Stable release')
        self.spec = dict(repo=REPO, question='Is the light on when idle?', component='Activity light',
                         issue=52, summary='The light stayed on with no tasks.', fix=self.fix,
                         change='Require a positive task count.', through='v2',
                         before=dict(path=UI, lines=[1, 1]), edits=[dict(path=UI, lines=[1, 1])],
                         regression=dict(path=TEST, lines=[1, 3], name='test_idle'), dependencies=[WIDGET])
        self.issue = dict(number=52, id=123, html_url=f'https://github.com/{REPO}/issues/52',
                          created_at='2026-12-02T00:00:00Z', state='closed', body='PRIVATE-MARKER')
        self.releases = [release('v3', 8), release('v2', 6), release('rc', 5, prerelease=True),
                         release('draft', 4, draft=True, published_at=None), release('v1', 1)]

    def git(self, *args, day=6):
        stamp = f'2026-12-{day:02d}T08:00:00Z'
        return subprocess.check_output(
            ['git', '-c', 'user.name=Example', '-c', 'user.email=fixture@example.invalid', *args],
            cwd=self.root, env=dict(os.environ, GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        ).decode().strip()

    def commit(self, day, message, changes):
        for path, contents in changes.items():
            target = self.root / path
            target.parent.mkdir(exist_ok=True)
            target.write_text(contents)
        self.git('add', '--all')
        self.git('commit', '-qm', message, day=day)
        return self.git('rev-parse', 'HEAD')

    def get(self, repo, endpoint):
        self.assertEqual(repo, REPO)
        return deepcopy({'': dict(full_name=REPO, private=False, default_branch='main'),
                         'issues/52': self.issue, 'releases?per_page=100&page=1': self.releases}[endpoint])

    def capture(self, **changes):
        return issue_trace.capture(dict(self.spec, **changes), self.root, self.get, OBSERVED)

    def test_published_order_history_and_open_review_survive_offline_replay(self):
        (self.root / UI).write_text('Uncommitted changes must be ignored')
        record = decode(encode(self.capture()))
        self.assertNotIn(b'PRIVATE-MARKER', encode(record))
        result = issue_trace.verify(record, self.root)
        self.assertEqual(result['observed_at'], OBSERVED)
        self.assertEqual([(r['tag'], r['commit'], r['contains']) for r in result['releases']],
                         [('v1', self.old, False), ('v2', self.new, True)])
        self.assertEqual(result['changes'][0]['release']['lines'], [2, 2])
        self.assertIn(('open', WIDGET), [(r['state'], r['dependency']) for r in result['review']])
        added, = [r for r in result['review'] if r['dependency'] == TEST]
        self.assertIsNone(added['before_sha256'])
        self.assertEqual(added['state'], 'open')
        self.assertEqual(result['regression']['name'], 'test_idle')
        self.assertEqual(result['regression']['status'], 'not_run')
        self.releases.reverse()
        self.assertEqual(issue_trace.verify(record, self.root, self.get), result)

    def test_no_cited_regression_is_an_explicit_gap(self):
        result = issue_trace.verify(self.capture(regression=None), self.root)
        self.assertIsNone(result['regression'])

    def test_header_only_or_empty_test_is_not_a_regression_check(self):
        for name, lines in [('test_idle', [1, 1]), ('test_stub', [4, 5])]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.capture(regression=dict(path=TEST, name=name, lines=lines))

    def test_forged_unchanged_dependency_cannot_suppress_review_on_replay(self):
        record = self.capture()
        hashes = record['proof']['files'][WIDGET]
        hashes[1] = hashes[0]
        with self.assertRaises(ValueError):
            issue_trace.verify(record, self.root)

    def test_fresh_list_catches_omitted_earlier_release_that_contains_fix(self):
        record = self.capture()
        self.git('tag', 'v1.1', self.fix)
        self.releases.append(release('v1.1', 3))
        with self.assertRaises(ValueError):
            issue_trace.verify(record, self.root, self.get)
        with self.assertRaises(ValueError):
            self.capture()

    def test_release_without_unambiguous_publication_order_is_rejected(self):
        self.releases[-1]['published_at'] = self.releases[1]['published_at']
        with self.assertRaises(ValueError):
            self.capture()

    def test_moved_tag_fails_even_when_both_commits_contain_the_fix(self):
        record = self.capture()
        self.git('tag', '-f', 'v2', self.fix)
        with self.assertRaises(ValueError):
            issue_trace.verify(record, self.root)

    def test_matching_patch_cannot_replace_ancestry_or_an_exact_issue_reference(self):
        other = self.git('commit-tree', self.fix + '^{tree}', '-p', self.old,
                         '-m', 'Hide idle state\n\nFixes #520.', day=3)
        self.git('tag', '-f', 'v2', other)
        for fix in (self.fix, other):
            with self.subTest(fix=fix), self.assertRaises(ValueError):
                self.capture(fix=fix)

    def test_issue_closure_without_matching_commit_or_evidence_is_insufficient(self):
        for change in [dict(fix=self.new), dict(edits=[dict(path=UI, lines=[2, 2])]),
                       dict(regression=dict(self.spec['regression'], name='test_unrelated')),
                       dict(dependencies=['../outside.py'])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.capture(**change)
        self.issue['pull_request'] = {}
        with self.assertRaises(ValueError):
            self.capture()

    def test_retained_ancestry_does_not_hide_a_revert_or_an_ambiguous_match(self):
        for source in [OLD, NEW + NEW]:
            self.commit(5, 'Revise display', {UI: source + GUARD})
            self.git('tag', '-f', 'v2')
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.capture()
