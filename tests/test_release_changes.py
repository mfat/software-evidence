"""Integration of the reader, verifier and optional changes in an existing release archive."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import core, issue_trace, release_changes, release_history
from tests.test_release_page import Reader


class Publication(TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.tmp / 'archive'
        shutil.copytree(core.DATA / 'releases', self.root)
        self.selection = self.root / 'comparison.json'
        self.raw = (self.root / 'trace.json').read_bytes()

    def test_nested_links_and_dates_are_bound_to_the_originals(self):
        site = self.tmp / 'page'
        core.build(site, *core.load(), no_trust=True, with_releases=True)
        section = core.read(site / 'catalog.json')['release_history']
        link = section['comparison']
        self.assertIn(link['page'], Reader((site / 'index.html').read_bytes()).links)
        self.assertIn('compare.html', Reader((site / section['page']).read_bytes()).links)
        for name in ('page', 'path'):
            key = 'sha256' if name == 'path' else 'page_sha256'
            self.assertEqual(link[key], core.sha((site / link[name]).read_bytes()))
        report = core.read(site / link['path'])
        self.assertEqual(report['trace_sha256'], core.sha(self.raw))
        self.assertEqual(report['trace'], issue_trace.describe(core.decode(self.raw)))
        for side in (report['pair']['before'], report['pair']['after']):
            original = core.read(site / 'releases/versions' / side['original'] / 'record.json')
            self.assertEqual(side['observed_at'], original['observed_at'])
        for url in Reader((site / link['page']).read_bytes()).links:
            if not url.startswith(('https://', '#')):
                self.assertTrue((site / 'releases' / url.split('#')[0]).is_file(), url)

    def test_cli_reproduces_the_published_comparison_and_works_without_an_issue(self):
        cmd = [sys.executable, '-B', '-S', '-m', 'portal', 'releases', 'compare', '--archive', str(self.root),
               '--before', 'v4.9.0', '--after', 'v4.9.1']
        actual = subprocess.check_output(cmd + ['--trace', str(self.root / 'trace.json')], cwd=core.BASE)
        files = release_history.render(self.root)
        self.assertEqual(actual, files['compare.json'])
        self.selection.write_bytes(core.encode(dict(before='v4.9.0', after='v4.9.1', trace_sha256=None)))
        simple = release_history.render(self.root)
        self.assertEqual(subprocess.check_output(cmd, cwd=core.BASE), simple['compare.json'])
        self.assertNotIn('trace.json', simple)
        self.selection.unlink()
        history = release_history.render(self.root)
        self.assertNotIn('compare.html', history)
        self.assertEqual(release_history.manifest(files), release_history.manifest(history))

    def test_digest_mismatch_wrong_repository_or_substitution_is_rejected(self):
        path = self.root / 'trace.json'
        path.write_bytes(self.raw + b' ')
        with self.assertRaises(ValueError):
            release_history.render(self.root)
        record = core.decode(self.raw)
        record['spec']['repo'] = 'other/sample'
        with self.assertRaises(ValueError):
            release_changes.compare(self.root, 'v4.9.0', 'v4.9.1', record)
        record = core.decode(self.raw)
        record['proof']['changes'][0]['release']['sha256'] = '0'*64
        with self.assertRaises(ValueError):
            issue_trace.describe(record)

    def test_replay_never_contacts_a_provider_after_independent_pin_mismatch(self):
        from argparse import Namespace
        args = Namespace(operation='verify-trace', record=self.root / 'trace.json', expected='0'*64, fetch=True)
        with patch.object(issue_trace, 'fetch_and_verify') as check, self.assertRaises(ValueError):
            release_changes.main(args)
        check.assert_not_called()

    def test_rebuild_and_publication_require_both_metadata_and_complete_git_history(self):
        workflow = (core.BASE / '.github/workflows/pages.yml').read_text()
        self.assertLess(workflow.index('releases verify-trace --record public/releases/trace.json --fetch'),
                        workflow.index('actions/upload-pages-artifact'))
        for path in ('compare.html', 'compare.json', 'trace.json'):
            self.assertIn('releases/' + path, workflow)
        record = core.decode(self.raw)
        with patch.object(issue_trace, '_metadata', return_value={}), \
             patch.object(issue_trace.git, '_git') as git, self.assertRaises(ValueError):
            issue_trace.fetch_and_verify(record)
        git.assert_not_called()
