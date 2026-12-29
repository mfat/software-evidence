"""Test the fresh-run reader with synthetic input and no network or application execution."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from subprocess import CompletedProcess
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, behavior_agent, project_scan, project_site, projects
from portal.core import decode, encode, read, sha
from tests.test_behavior_plan import entry
from tools import replay_onboarding as audit


class TrialRecords(TestCase):
    def setUp(self):
        self.where = dict(repo='example/guide', revision='a'*40, run=123, attempt=3)
        self.pins, self.reports, self.selected = {}, {}, {}
        python = entry('src/page.py', '''import subprocess
def check(value):
    return value.startswith("https:")
def demo():
    subprocess.run(["example"])
''')
        native = entry('src/sample.c', 'void sample(void) { fopen(path, "rb"); }')
        for key, source in [('native', native), ('reader', python)]:
            p = self.pins[key] = dict(id=key, repo='example/' + key, name=key,
                                      tag='v1', commit='b'*40, roots=['src'])
            snapshot = dict(branch='main', commit='c'*40, checked_at='2026-12-28T10:00:00+00:00',
                            latest_tag=None, latest_commit=None)
            versions = [project_scan.scan(key, commit, [source]) for commit in (p['commit'], snapshot['commit'])]
            self.reports[key] = projects.assemble(p, snapshot, *versions, origin=self.where)
            self.selected[key] = next(c['id'] for c in versions[0]['calls'] if c['observation'])
        p = self.pins['reader']
        target = behavior.chosen(p, [python], 'src/page.py:check')
        request = behavior_agent.request(p, target)
        pair = dict(input='https-host', expect='true', control='domain', control_expect='false')
        reply = dict(request_sha256=sha(encode(request)), pairs=[pair])
        draft = behavior_agent.draft(p, target, request, reply)
        self.plan = behavior.discover(p, [python], drafts=[draft], examples_only=True)
        self.results = {'reader': self.measured('PP')}
        self.enterContext(patch.object(audit.onboarding, 'inputs',
                                       return_value=(self.pins, {'reader': self.plan}, self.selected)))

    def measured(self, states):
        result = dict(plan_sha256=sha(encode(self.plan)), states=[states])
        return behavior.report(self.plan, result, self.where)


class ReplayOnboarding(TrialRecords):
    def setUp(self):
        super().setUp()
        self.download = self.enterContext(patch.object(audit.deployed, 'verify', side_effect=self.publish))
        self.clone = self.enterContext(patch.object(audit, 'clone_tag'))
        self.fetch = self.enterContext(patch.object(audit.git, '_git'))
        self.cli = self.enterContext(patch.object(audit.subprocess, 'run', side_effect=self.command))
        self.options = dict(collection='onboarding', observations=self.selected)
        self.change = {}
        self.base = 'https://example.invalid/guide/'
        self.expected = 'f'*64

    def publish(self, base, expected, *, attempts, refresh, keep):
        self.assertEqual((base, expected, attempts), (self.base + 'onboarding/', self.expected, 6))
        project_site.save(keep, self.reports, self.results, **self.options)
        files = {p.relative_to(keep).as_posix(): sha(p.read_bytes()) for p in keep.rglob('*') if p.is_file()}
        return dict(manifest_sha256=self.expected, files=files)

    def command(self, args, **kwargs):
        def flag(key):
            return args[args.index('--' + key) + 1]
        key = flag('project')
        path = Path(flag('report'))
        row = read(path)
        self.assertEqual(flag('publication'), 'example/guide@123.3')
        self.assertEqual(flag('registry'), str(audit.onboarding.ROOT / 'projects'))
        self.assertEqual(flag('expected'), sha(path.read_bytes()))
        self.assertEqual(Path(flag('git')).name, key + '.git')
        v = dict(pin=self.pins[key], project=key, origin=self.where, sha256=flag('expected'),
                 publication_check='match', verification=dict(row['verification'], independent_digest='match',
                                                              source_replay='match'))
        if path.name == 'report.json':
            self.assertNotIn('--plans', args)
            v.update(registry='match', git='match', runtime='not_run')
            if '--id' in args:
                self.assertEqual(flag('id'), self.selected[key])
                call = next(c for c in row['release']['calls'] if c['id'] == flag('id'))
                v.update(revision='release', commit=self.pins[key]['commit'], call=call)
            else:
                v.update(release=row['release']['counts'], branch=row['branch']['counts'])
        else:
            self.assertEqual(flag('plans'), str(audit.onboarding.ROOT / 'behavior'))
            v['verification']['behavioral_replay'] = 'match'
            if path.name == 'behavior.json':
                v.update(counts=row['counts'])
            else:
                self.assertEqual(flag('id'), row['id'])
                v.update(commit=self.pins[key]['commit'], id=row['id'], cases=row['cases'],
                         replayed_cases=2, status=row['status'])
        v.update(self.change.get(args[5] + '/' + args[6], {}))
        return CompletedProcess(args, 0, encode(v))

    def test_replays_source_twice_per_project_and_only_the_selected_python_pair(self):
        with patch.dict(audit.os.environ, GITHUB_JOB='replay-onboarding', BASE=self.base, EXPECTED=self.expected), \
             patch.object(audit.identity, 'origin', return_value=self.where), \
             patch.object(audit.identity, 'check_revision') as revision, redirect_stdout(StringIO()) as output:
            audit.main()
        revision.assert_called_once_with(self.where)
        self.assertEqual(self.download.call_args.kwargs['refresh'], '123-3')
        rows = [decode(line.removeprefix('REPLAY ').encode()) for line in output.getvalue().splitlines()]
        self.assertEqual([r['project'] for r in rows], ['native', 'reader'])
        for row in rows:
            self.assertEqual(row['call_id'], self.selected[row['project']])
            self.assertEqual(row['manifest_sha256'], self.expected)
            self.assertEqual(row['source_runtime'], 'not_run')
        self.assertNotIn('answer_id', rows[0])
        self.assertEqual(rows[1]['counts']['controls'], 1)
        self.assertEqual(rows[1]['answer_checks']['behavioral_replay'], 'match')
        self.assertEqual(self.clone.call_count, 2)
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(self.cli.call_count, 6)
        for call in self.fetch.call_args_list:
            self.assertEqual(call.args[-1], 'c'*40)
            self.assertIn('--no-recurse-submodules', call.args)
            self.assertIn(call.args[-2], {'https://github.com/example/' + key + '.git' for key in self.pins})
        self.assertFalse(self.download.call_args.kwargs['keep'].exists())

    def test_wrong_collection_selection_attempt_or_absent_plan_stops_before_cloning(self):
        for field, value in [('collection', None), ('observations', None)]:
            with patch.dict(self.options, {field: value}), self.assertRaises(ValueError):
                audit.replay(self.base, self.expected, self.where)
        with self.assertRaises(ValueError):
            audit.replay(self.base, self.expected, dict(self.where, attempt=9))
        with patch.dict(self.results, {}, clear=True), self.assertRaises(ValueError):
            audit.replay(self.base, self.expected, self.where)
        self.clone.assert_not_called()

    def test_rejects_wrong_digests_wrong_call_incomplete_control_and_unreplayed_behavior(self):
        for cmd, change in [('projects/verify', dict(sha256='0'*64)),
                            ('projects/verify', dict(call={})),
                            ('projects/verify', dict(registry='not_supplied')),
                            ('behavior/verify', dict(verification={})),
                            ('projects/verify-answer', dict(replayed_cases=1)),
                            ('projects/verify-answer', dict(cases=[]))]:
            self.change = {cmd: change}
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.replay(self.base, self.expected, self.where)
        self.change = {}
        self.results['reader'] = self.measured('PF')
        with self.assertRaisesRegex(ValueError, 'control'):
            audit.replay(self.base, self.expected, self.where)
