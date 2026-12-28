"""Exercise the result protocol and release pins without fetching or running app code."""
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from portal import probe_runner as runner
from portal.core import sha


class ProbeExecution(unittest.TestCase):
    def setUp(self):
        self.path = 'src/sshpilot/core/interaction/policy.py'
        self.data = b'synthetic bytes only'
        self.pin = ('a' * 40, {self.path: sha(self.data)})
        pins = patch.dict(runner.PINS, sshpilot=self.pin)
        pins.start()
        self.addCleanup(pins.stop)
        child = patch.object(runner.subprocess, 'run')
        self.child = child.start()
        self.addCleanup(child.stop)
        self.errors = dict.fromkeys(runner.CASES['sshpilot'], 'error')

    def test_wrong_missing_or_extra_inputs_refused_before_launch(self):
        for inputs in ({}, {self.path: b'changed'}, {self.path: self.data, 'extra.py': b''}):
            with self.subTest(paths=list(inputs)), self.assertRaises(ValueError):
                runner._run('sshpilot', inputs)
        with patch.object(runner, 'source_files', return_value=[
                (self.path, 'b'*40, self.data, 'Skipped entry')]):
            with self.assertRaises(ValueError):
                runner.run_from_git('sshpilot', Path('fixture'))
        self.child.assert_not_called()

    def test_only_pinned_file_and_private_environment_reach_child(self):
        def inspect(argv, *, cwd, env, **kwargs):
            self.assertEqual(argv[1:4], ['-I', '-S', '-B'])
            self.assertEqual(Path(argv[4]).name, 'sshpilot.py')
            self.assertEqual({p.name: p.read_bytes() for p in cwd.iterdir()}, {'policy.py': self.data})
            self.assertNotIn('GITHUB_TOKEN', env)
            self.assertEqual(Path(env['HOME']), cwd)
            self.assertEqual(kwargs['stdin'], subprocess.DEVNULL)
            self.assertEqual(kwargs['stderr'], subprocess.DEVNULL)
            self.assertGreater(kwargs['timeout'], 0)
            return subprocess.CompletedProcess(argv, 1, b'credential-display pass\nheadless-secret-policy fail\n')

        self.child.side_effect = inspect
        repo = Path('fixture')
        blobs = [(self.path, 'b'*40, self.data, ''), ('src/unrelated.py', 'c'*40, b'ignored', '')]
        with patch.dict(os.environ, GITHUB_TOKEN='synthetic'), patch.object(
                runner, 'source_files', return_value=blobs) as files:
            item = runner.run_from_git('sshpilot', repo)
        files.assert_called_once_with(repo, self.pin[0], 'sshpilot')
        self.child.assert_called_once()
        self.assertFalse(self.child.call_args.kwargs['cwd'].exists())
        self.assertEqual(item['results'], {'credential-display': 'pass', 'headless-secret-policy': 'fail'})

    def test_complete_ordered_transcript_and_matching_exit_required(self):
        first = 'credential-display pass\n'
        second = 'headless-secret-policy pass\n'
        success = first + second
        self.assertEqual(runner.parse_results('sshpilot', 0, success),
                         dict.fromkeys(runner.CASES['sshpilot'], 'pass'))
        for code, text in ((0, ''), (0, first), (0, first*2), (0, second+first),
                           (0, success+'unexpected\n'), (0, 'x'*1025), (0, success.replace('pass', 'fail')),
                           (1, success), (2, success), (-9, success), (0, success.replace('pass', 'ok'))):
            with self.subTest(code=code, text=text[:64]):
                self.assertEqual(runner.parse_results('sshpilot', code, text), self.errors)

    def test_child_error_timeout_or_non_ascii_never_become_results(self):
        self.child.side_effect = [
            OSError('private path'), subprocess.TimeoutExpired('synthetic', 40, output=b'private'),
            subprocess.CompletedProcess([], 0, b'private\xff'),
            subprocess.CompletedProcess([], 2, b'private'),
        ]
        for _ in range(4):
            self.assertEqual(runner._run('sshpilot', {self.path: self.data}), self.errors)


class ProbeReport(unittest.TestCase):
    def setUp(self):
        self.origin = dict(repo=runner.REPO, job='probes', run=172, attempt=2, revision='b'*40)
        self.env = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY=runner.REPO, GITHUB_REF='refs/heads/main',
                        GITHUB_RUN_ID='172', GITHUB_RUN_ATTEMPT='2', GITHUB_SHA='b'*40, GITHUB_JOB='probes')
        self.projects = {key: {'commit': pin[0]} for key, pin in runner.PINS.items()}
        self.report = dict(schema='software-evidence/probes/1', origin=self.origin,
                           checked='2026-12-28T12:30:00+00:00', platform='ubuntu-24.04', python='3.12.3',
                           projects={key: dict(**deepcopy(runner.recipe(key)),
                                              results=dict.fromkeys(runner.CASES[key], 'pass'))
                                     for key in self.projects})

    def test_live_report_must_match_run_attempt_and_revision(self):
        with patch.dict(os.environ, self.env, clear=True):
            runner.validate(self.report, self.projects, live=True)
            for changes in (dict(run=173), dict(attempt=1), dict(revision='c'*40)):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    runner.validate(dict(self.report, origin=dict(self.origin, **changes)), self.projects, live=True)
            with patch.dict(os.environ, GITHUB_REF='refs/heads/other'), self.assertRaises(ValueError):
                runner.validate(self.report, self.projects, live=True)

    def test_invalid_origin_rejected_offline(self):
        for changes in (dict(repo='other/repo'), dict(job='pages'), dict(revision='main'), dict(extra=True),
                        dict(attempt=0), dict(attempt=True), dict(run=-1), dict(run='172')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                runner.validate(dict(self.report, origin=dict(self.origin, **changes)), self.projects)

    def test_only_known_complete_case_outcomes_are_reportable(self):
        results = self.report['projects']['sshpilot']['results']
        results.update({'credential-display': 'fail', 'headless-secret-policy': 'error'})
        runner.validate(self.report, self.projects)
        for invalid in ({}, {'credential-display': 'pass'}, dict(results, extra='pass'),
                        {**results, 'credential-display': 'skipped'}):
            report = deepcopy(self.report)
            report['projects']['sshpilot']['results'] = invalid
            with self.subTest(results=invalid), self.assertRaises(ValueError):
                runner.validate(report, self.projects)
        del self.report['projects']['sshpilot']
        with self.assertRaises(ValueError):
            runner.validate(self.report, self.projects)

    def test_release_source_runner_and_driver_digests_bound_to_results(self):
        for field in ('inputs', 'drivers'):
            for path in self.report['projects']['flickterm'][field]:
                report = deepcopy(self.report)
                report['projects']['flickterm'][field][path] = '0'*64
                with self.subTest(path=path), self.assertRaises(ValueError):
                    runner.validate(report, self.projects)
        self.projects['sshpilot']['commit'] = 'c'*40
        with self.assertRaises(ValueError):
            runner.validate(self.report, self.projects)
        self.report['projects']['sshpilot']['commit'] = 'c'*40
        with self.assertRaises(ValueError):
            runner.validate(self.report, self.projects)
