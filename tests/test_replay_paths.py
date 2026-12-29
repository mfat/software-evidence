"""Deployed source paths must agree with the build, reader and fresh Git replay."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
import subprocess
from unittest import TestCase
from unittest.mock import patch

from portal import path_page, project_paths
from portal.core import encode, inventory, sha
from tests.test_path_page import example
from tools import replay_answers, replay_paths


class PublishedPaths(TestCase):
    def setUp(self):
        self.record = r = example()
        self.pin, self.where = r['project'], r['origin']
        self.selection = dict(project='example', commit=self.pin['commit'], question=r['question'])
        r.update(schema=project_paths.SCHEMA, selection=self.selection, runtime='not_run',
                 result='reaches', argument_index_base=0, replay='never execute published text',
                 snapshot=dict(commit=r['review']['commit'], branch='main', latest_tag=None,
                               latest_commit=None, checked_at=r['observed_at']))
        self.name = 'projects/example/path.'
        self.files = {self.name + 'json': encode(r), self.name + 'html': path_page.render(r)}
        self.manifest = inventory(self.files).decode()
        self.fetch = self.enterContext(patch.object(replay_answers, 'build_opener')).return_value.open
        self.fetch.side_effect = lambda url, timeout: BytesIO(self.files[url.split('?')[0].removeprefix(replay_answers.SITE)])
        self.enterContext(patch.object(replay_answers, 'sleep'))
        self.clone = self.enterContext(patch.object(replay_answers, 'clone_tag'))
        self.git = self.enterContext(patch.object(replay_paths.git, '_git'))
        self.cli = self.enterContext(patch.object(subprocess, 'run'))
        self.verdict = dict(r, pin=self.pin, sha256=sha(encode(r)), registry='match',
                            publication_check='match', verification=dict(
                                internal_consistency='match', source_replay='match', independent_digest='match',
                                behavioral_replay='not_applicable', expectation='not_applicable'))

    def replay(self, manifest=None):
        self.cli.return_value.stdout = encode(self.verdict)
        with redirect_stdout(StringIO()) as output:
            replay_paths.replay({'example': self.pin}, {'example': self.selection}, self.where,
                                inventory(self.files).decode() if manifest is None else manifest)
        return output.getvalue()

    def test_exact_pages_and_git_objects_and_local_command(self):
        self.assertIn(self.verdict['sha256'], self.replay('0' * 64 + '  catalog.json\n' + self.manifest))
        self.assertEqual([c.args[0] for c in self.fetch.call_args_list],
                         [replay_answers.SITE + self.name + ext + '?run=42-1-1' for ext in ('json', 'html')])
        clone, pin = self.clone.call_args.args
        self.assertEqual(pin, self.pin)
        self.assertEqual(self.git.call_args.args[-2:], ('https://github.com/owner/desktop.git', 'c' * 40))
        self.assertTrue(self.git.call_args.kwargs['fetch'])
        command, = self.cli.call_args.args
        self.assertEqual(command[1:7], ['-B', '-S', '-m', 'portal', 'projects', 'verify-path'])
        self.assertNotIn(self.record['replay'], command)
        self.assertEqual(command[command.index('--git') + 1], str(clone))
        self.assertEqual(command[command.index('--publication') + 1], 'publisher/checks@42.1')
        self.assertEqual(command[command.index('--expected') + 1], self.verdict['sha256'])
        self.assertFalse(Path(command[command.index('--report') + 1]).exists())
        self.assertTrue(self.cli.call_args.kwargs['check'])

    def test_same_commit_needs_no_second_fetch(self):
        self.record['snapshot']['commit'] = self.record['review']['commit'] = self.pin['commit']
        self.files[self.name + 'json'] = encode(self.record)
        self.files[self.name + 'html'] = path_page.render(self.record)
        self.verdict['sha256'] = sha(encode(self.record))
        self.replay()
        self.clone.assert_called_once()
        self.git.assert_not_called()

    def test_reject_incomplete_or_unexpected_paths_before_download(self):
        for bad in ('', self.manifest.splitlines()[0], self.manifest * 2,
                    self.manifest.replace('example/', 'other/'), self.manifest.replace('example/', '../'),
                    self.manifest.replace(self.verdict['sha256'], 'bad')):
            with self.subTest(manifest=bad), self.assertRaises(ValueError):
                self.replay(bad)
        for bad in ('../path.json', 'https://example.invalid/' + self.name + 'html', self.name + 'js'):
            with self.assertRaises(ValueError):
                replay_answers.download(bad, '0' * 64, self.where, path_file=True)
        self.fetch.assert_not_called()

    def test_reject_stale_bytes_and_rehashed_reader_disagreement(self):
        for name, raw in self.files.items():
            self.files[name] = raw + b' '
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                self.replay(self.manifest)
            self.files[name] = raw
        html = self.name + 'html'
        self.files[html] = self.files[html].replace(b'Source only.', b'Runtime confirmed.')
        with self.assertRaisesRegex(ValueError, 'disagree'):
            self.replay()
        self.clone.assert_not_called()

    def test_reject_substituted_record_or_checkout_before_clone(self):
        for changes in (dict(origin=dict(self.where, attempt=2)), dict(origin=dict(self.where, revision='e' * 40)),
                        dict(project=dict(self.pin, repo='other/repo')), dict(selection={}),
                        dict(snapshot=dict(self.record['snapshot'], commit='--upload-pack=other')),
                        dict(snapshot=dict(self.record['snapshot'], commit='0' * 40))):
            self.files[self.name + 'json'] = encode(dict(self.record, **changes))
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.replay()
        with patch.dict(os.environ, GITHUB_JOB='replay-answers'), \
                patch.object(replay_paths.identity, 'origin', return_value=self.where), \
                patch.object(replay_paths.identity, 'checkout', return_value='0' * 40), \
                self.assertRaisesRegex(ValueError, 'generator commit'):
            replay_paths.main()
        self.clone.assert_not_called()
        self.git.assert_not_called()

    def test_cli_must_confirm_publication_and_same_path(self):
        for key in ('steps', 'operation', 'review', 'limits', 'dependencies', 'verification',
                    'sha256', 'publication_check', 'origin'):
            with self.subTest(key=key), patch.dict(self.verdict, {key: None}), self.assertRaises(ValueError):
                self.replay()
