"""Model proposals never select a command or change what a reviewed adapter runs."""
from pathlib import Path
import os
import subprocess
import unittest
from unittest.mock import patch

from portal import agent_behavior as behavior
from portal.core import BASE, sha


class AgentBehavior(unittest.TestCase):
    def setUp(self):
        self.repo = Path('fixture')
        sources = patch.object(behavior, 'source_files')
        self.files = sources.start()
        self.addCleanup(sources.stop)
        child = patch.object(behavior.subprocess, 'run')
        self.child = child.start()
        self.addCleanup(child.stop)

    @staticmethod
    def context(key):
        ident, spec = next((k, v) for k, v in behavior.ADAPTERS.items() if v['record']['project'] == key)
        return dict(record=dict(spec['record'], id=ident), filesha256=spec['filesha256'])

    def test_unknown_records_do_not_even_open_git(self):
        for record in (None, {}, {'id': 'a'*64}, {'id': []}):
            result = behavior.run(dict(record=record), self.repo)
            self.assertEqual(result['outcome'], 'not_run')
            self.assertEqual(result['drivers'], {})
        self.files.assert_not_called()
        self.child.assert_not_called()

    def test_conflicting_record_pin_never_starts_a_check(self):
        for key in ('sshpilot', 'flickterm'):
            for field in ('path', 'project', 'commit', 'blob', 'line', 'filesha256'):
                with self.subTest(key=key, field=field):
                    context = self.context(key)
                    target = context if field == 'filesha256' else context['record']
                    target[field] = 'changed'
                    self.assertEqual(behavior.run(context, self.repo)['outcome'], 'error')
        self.files.assert_not_called()
        self.child.assert_not_called()

    def test_missing_changed_or_unreadable_blob_never_launches(self):
        for key in ('sshpilot', 'flickterm'):
            context = self.context(key)
            record = context['record']
            for entries in ([], [(record['path'], record['blob'], None, 'skipped')],
                            [(record['path'], record['blob'], b'unreviewed', '')]):
                self.files.return_value = entries
                self.assertEqual(behavior.run(context, self.repo)['outcome'], 'error')
                self.files.assert_called_with(self.repo, record['commit'], key)
        self.child.assert_not_called()

    def simulate(self, key, exit_codes):
        # Replace the full input pin with a synthetic fixture. No child actually runs.
        context = self.context(key)
        context.update(lines=[[1, 'untrusted excerpt']], proposal='untrusted proposal')
        record = context['record']
        lines = [str(i).encode() for i in range(1, 201)]
        raw = b'\n'.join(lines)
        context['filesha256'] = sha(raw)
        self.files.return_value = [(record['path'], record['blob'], raw, '')]
        spec = behavior.ADAPTERS[record['id']]
        self.child.reset_mock()
        statuses = iter(exit_codes)

        def inspect(argv, *, cwd, env, **options):
            self.assertNotIn('GITHUB_TOKEN', env)
            self.assertEqual(Path(env['HOME']), cwd)
            self.assertEqual(options['stdin'], subprocess.DEVNULL)
            self.assertEqual(options['stdout'], subprocess.DEVNULL)
            self.assertEqual(options['stderr'], subprocess.DEVNULL)
            self.assertGreater(options['timeout'], 0)
            self.assertNotIn('untrusted', repr(argv))
            start, end = spec['lines']
            self.assertEqual((cwd/'reviewed.inc').read_bytes(), b'\n'.join(lines[start-1:end])+b'\n')
            driver = Path(spec['driver'])
            self.assertEqual((cwd/driver.name).read_bytes(), (BASE/driver).read_bytes())
            status = next(statuses)
            if isinstance(status, Exception):
                raise status
            return subprocess.CompletedProcess(argv, status)

        self.child.side_effect = inspect
        with patch.dict(spec, filesha256=sha(raw)), patch.dict(os.environ, GITHUB_TOKEN='fixture'):
            result = behavior.run(context, self.repo)
        self.assertFalse(self.child.call_args.kwargs['cwd'].exists())
        self.assertEqual(set(result), {'outcome', 'drivers', 'method', 'limit'})
        self.assertEqual(result['drivers'], {spec['driver']: sha((BASE/spec['driver']).read_bytes())})
        return result['outcome']

    def test_fixed_commands_and_isolated_source_only(self):
        self.assertEqual(self.simulate('sshpilot', [0]), 'pass')
        self.assertEqual(self.child.call_args.args[0][1:4], ['-I', '-S', '-B'])
        self.assertEqual(self.simulate('flickterm', [0, 0]), 'pass')
        self.assertEqual(self.child.call_args_list[0].args[0][:2], ['cc', '-std=c11'])
        self.assertEqual(self.child.call_count, 2)

    def test_failure_setup_error_and_timeout_are_distinct(self):
        self.assertEqual(self.simulate('sshpilot', [1]), 'fail')
        self.assertEqual(self.simulate('sshpilot', [2]), 'error')
        self.assertEqual(self.simulate('flickterm', [1]), 'error')
        self.child.assert_called_once()
        self.assertEqual(self.simulate('flickterm', [0, 1]), 'fail')
        self.assertEqual(self.simulate('flickterm', [0, subprocess.TimeoutExpired('check', 15)]), 'error')
