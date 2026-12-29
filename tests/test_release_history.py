"""Publish two releases and correct a statement about a synthetic project without running it."""
import argparse
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, project_answer, project_scan, project_site, projects, release_history as history
from portal.core import decode, encode, read, sha
from tests.test_behavior_plan import entry


OBSERVED = '2026-12-20T10:00:00+00:00'
FIRST = '2026-12-21T10:00:00+00:00'
SECOND = '2026-12-22T10:00:00+00:00'
LATER = '2026-12-23T10:00:00+00:00'
AMENDED = 'The example and its contrasting control both returned their expected paths.'
REASON = 'The earlier note omitted the control.'


def documents(tag, commit, *, repo='example/sample', outcomes='PP'):
    """Use the production record builders with synthetic source and explicit test outcomes."""
    pin = dict(id='sample', name='Sample', repo=repo, tag=tag, commit=commit, roots=['reader.py'])
    origin = dict(repo='example/evidence', revision='c' * 40, run=45, attempt=1)
    files = [entry('reader.py', '''from urllib.parse import urlsplit
def part(value):
    return urlsplit(value).path
''')]
    scan = project_scan.scan(pin['id'], commit, files)
    snapshot = dict(branch='HEAD', commit=commit, latest_tag=None, latest_commit=None, checked_at=OBSERVED)
    report = projects.assemble(pin, snapshot, scan, scan, origin=origin)
    target = behavior.chosen(pin, files, 'reader.py:part')
    request = behavior.agent.request(pin, target)
    pair = dict(input='rtsp-feed', expect='path-feed', control='rtsp-live', control_expect='path-live')
    reply = dict(request_sha256=sha(encode(request)), pairs=[pair])
    draft = behavior.agent.draft(pin, target, request, reply)
    plan = behavior.discover(pin, files, drafts=[draft], examples_only=True)
    execution = dict(plan_sha256=sha(encode(plan)), states=[outcomes])
    result = behavior.report(plan, execution, origin, observed_at=OBSERVED)
    answer, = project_answer.records(result)
    return dict(report=report, plan=plan, result=result, answer=answer)


class ReleaseHistory(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.a, self.b = documents('v1', 'a' * 40), documents('v2', 'b' * 40)
        self.enterContext(patch.object(behavior, 'execute', side_effect=AssertionError('Reran the application')))
        self.first = history.append(self.root, self.a, 'First published path example.', FIRST)

    def publish_b(self):
        return history.append(self.root, self.b, 'The example returned its expected path.', SECOND)

    def test_capture_checks_site_plan_and_answer_before_archiving(self):
        site = self.root / 'standalone'
        project_site.save(site, {'sample': self.b['report']}, {'sample': self.b['result']})
        answer = self.b['answer']['id']
        leaf = site / 'sample' / f'answer-{answer}.json'
        for plan, ident in ((self.a['plan'], answer), (self.b['plan'], '0' * 64)):
            with self.subTest(ident=ident), self.assertRaises(ValueError):
                history.capture(self.root, site, plan, ident, 'Wrong plan or question.')
        with patch.object(history.identity, 'now', return_value=SECOND):
            key = history.capture(self.root, site, self.b['plan'], answer, 'Recorded second release.')
        files = history.render(self.root)
        self.assertEqual(files[f'versions/{key}/answer.json'], leaf.read_bytes())
        self.assertEqual(files[f'versions/{key}/plan.json'], encode(self.b['plan']))
        self.assertEqual(files[f'versions/{key}/result.json'], (site / 'sample/behavior.json').read_bytes())
        leaf.write_bytes(leaf.read_bytes() + b' ')
        other = self.root / 'separate'
        with self.assertRaises(ValueError):
            history.capture(other, site, self.b['plan'], answer, 'Changed site.')
        self.assertFalse(other.exists())

    def test_build_checks_retained_manifest_before_replacing_nested_site(self):
        parser = argparse.ArgumentParser()
        history.parser(parser.add_subparsers())
        site = self.root / 'pages' / 'archive'
        retained = self.root / 'first.json'

        def build(*extra):
            values = ['releases', 'build', '--archive', self.root, '--out', site, *extra]
            with redirect_stdout(StringIO()):
                history.main(parser.parse_args(list(map(str, values))))

        with self.assertRaises(ValueError):
            build('--retain', site / 'manifest.json')
        build('--retain', retained)
        self.publish_b()
        build('--check', retained)
        prior = (site / 'catalog.json').read_bytes()
        changed = read(retained)
        changed['files'][f'versions/{self.first}/answer.json'] = '0' * 64
        modified = self.root / 'modified.json'
        modified.write_bytes(encode(changed))
        with self.assertRaises(ValueError):
            build('--check', retained, '--check', modified)
        self.assertEqual((site / 'catalog.json').read_bytes(), prior)
        for path, digest in read(retained)['files'].items():
            self.assertEqual(sha((site / path).read_bytes()), digest)

    def test_each_old_url_survives_upgrade_and_correction(self):
        first = history.render(self.root)
        a = history.manifest(first)
        second = self.publish_b()
        both = history.render(self.root)
        b = history.manifest(both)
        corrected = history.correct(self.root, second, AMENDED, REASON, LATER)
        latest = history.render(self.root)
        self.assertEqual(len({self.first, second, corrected}), 3)
        self.assertEqual(latest, history.render(self.root))
        for earlier, saved, count in ((first, a, 9), (both, b, 18)):
            self.assertEqual(saved['schema'], 'software-evidence/release-manifest/1')
            self.assertEqual(len(saved['files']), count)
            history.check(latest, saved)
            for path, digest in saved['files'].items():
                self.assertEqual(sha(earlier[path]), digest)
                self.assertEqual(latest[path], earlier[path])
        history.check(both, a)
        catalog = decode(latest['catalog.json'])
        self.assertEqual([row['id'] for row in catalog['entries']], [self.first, second, corrected])
        revision = catalog['entries'][-1]
        self.assertEqual(revision['corrects'], second)
        self.assertEqual(revision['statement'], AMENDED)
        self.assertEqual(revision['reason'], REASON)
        self.assertEqual(revision['published_at'], LATER)
        self.assertEqual(revision['observed_at'], OBSERVED)
        for key, raw in self.b.items():
            self.assertEqual(latest[f'versions/{corrected}/{key}.json'], encode(raw))
        for name in ('plan', 'result', 'answer', 'report', 'request', 'reply', 'source'):
            self.assertEqual(latest[f'versions/{corrected}/{name}.json'], both[f'versions/{second}/{name}.json'])

    def test_correcting_a_statement_cannot_change_a_failed_result(self):
        failed = documents('v2', 'b' * 40, outcomes='PF')
        original = history.append(self.root, failed, 'The example ran.', SECOND)
        updated = history.correct(self.root, original, 'The control failed.', REASON, LATER)
        files = history.render(self.root)
        self.assertEqual([row['status'] for row in decode(files['catalog.json'])['entries']],
                         ['supported', 'failed', 'failed'])
        for ident in (original, updated):
            self.assertEqual(files[f'versions/{ident}/result.json'], encode(failed['result']))

    def test_absent_tag_is_unavailable_until_published(self):
        (self.root / 'expected.json').write_bytes(encode(['v0', 'v1', 'v2']))
        files = history.render(self.root)
        self.assertEqual(set(decode(files['catalog.json'])['missing']), {'v0', 'v2'})
        self.assertIn(b'Unavailable', files['index.html'])
        self.publish_b()
        files = history.render(self.root)
        self.assertEqual(decode(files['catalog.json'])['missing'], ['v0'])
        self.assertIn(b'v0', files['index.html'])
        self.assertIn(b'Unavailable', files['index.html'])

    def test_refuse_unknown_target_backdate_and_second_correction_to_old_wording(self):
        second = self.publish_b()
        original = history.render(self.root)
        for target, date in (('0' * 64, LATER), ('../bad', LATER), (second, FIRST)):
            with self.subTest(target=target, date=date), self.assertRaises(ValueError):
                history.correct(self.root, target, AMENDED, REASON, date)
            self.assertEqual(history.render(self.root), original)
        history.correct(self.root, second, AMENDED, REASON, LATER)
        fixed = history.render(self.root)
        with self.assertRaises(ValueError):
            history.correct(self.root, second, 'A competing correction.', 'Another reason.', LATER)
        self.assertEqual(history.render(self.root), fixed)

    def test_reject_moved_tag_wrong_project_and_mixed_release_documents(self):
        original = history.render(self.root)
        for docs in (documents('v1', 'd' * 40), documents('v2', 'b' * 40, repo='other/sample'),
                     *[dict(self.b, **{k: self.a[k]}) for k in self.b]):
            with self.subTest(tag=docs['report']['project']['tag']), self.assertRaises(ValueError):
                history.append(self.root, docs, 'Second release.', SECOND)
            self.assertEqual(history.render(self.root), original)

    def test_changed_entry_or_archived_rendering_is_rejected(self):
        path = self.root / 'entries' / (self.first + '.json')
        original = read(path)
        for field in ('record', 'evidence', 'page_sha256'):
            altered = deepcopy(original)
            if field == 'record':
                altered['record']['statement'] = AMENDED
            elif field == 'evidence':
                altered['evidence']['answer']['answer'] = 'Unsupported replacement.'
            else:
                altered['page_sha256'] = '0' * 64
            path.write_bytes(encode(altered))
            with self.subTest(field=field), self.assertRaises(ValueError):
                history.render(self.root)

    def test_saved_manifest_catches_removed_and_rewritten_urls(self):
        files = history.render(self.root)
        saved = history.manifest(files)
        truncated = deepcopy(saved)
        truncated['files'].popitem()
        with self.assertRaises(ValueError):
            history.check(files, truncated)
        for path in saved['files']:
            altered = files.copy()
            del altered[path]
            with self.subTest(missing=path), self.assertRaises(ValueError):
                history.check(altered, saved)
            altered[path] = files[path] + b' '
            with self.subTest(changed=path), self.assertRaises(ValueError):
                history.check(altered, saved)
