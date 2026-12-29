"""Synthetic markers only. A failure must never print the inspected bytes."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from portal import __main__, behavior, core, project_site
from tests.test_behavior_plan import entry
from tests.test_replay_onboarding import TrialRecords
from tools.check_reader_privacy import check


PRIVATE = 'PrivateFixtureMarker'
TOKEN = 'sk-' + 'SyntheticOnly' * 3


class ReaderPrivacy(TrialRecords):
    def setUp(self):
        def marked(path, source):
            return entry(path, source.replace('["example"]', f'["{PRIVATE}"]')
                         .replace('fopen(path,', f'fopen("{PRIVATE}",'))

        self.enterContext(patch.dict(os.environ, OPENAI_API_KEY=TOKEN, PORTAL_GITHUB_TOKEN=TOKEN))
        self.enterContext(patch.object(behavior, 'execute', side_effect=AssertionError('Unexpected worker')))
        with patch('tests.test_replay_onboarding.entry', side_effect=marked):
            super().setUp()
        self.root = Path(self.enterContext(TemporaryDirectory())) / PRIVATE
        self.root.mkdir()
        self.site = self.root / 'site'
        self.registry = self.root / 'projects'
        self.registry.mkdir()
        for key, pin in self.pins.items():
            (self.registry / (key + '.json')).write_bytes(core.encode(pin))
        project_site.save(self.site, self.reports, self.results, collection='onboarding',
                          observations=self.selected)

    def screen(self, raw):
        self.assertFalse(PRIVATE.encode() in raw or TOKEN.encode() in raw, 'A synthetic marker escaped')
        check(raw)

    def cli(self, *args, status=1):
        log = StringIO()
        with patch.object(sys, 'argv', ['portal', *map(str, args)]), redirect_stdout(log), redirect_stderr(log):
            code = __main__.main()
        raw = log.getvalue().encode()
        self.screen(raw)
        self.assertTrue(raw)
        self.assertEqual(code, status)
        return raw

    def test_source_literals_environment_and_local_proposals_stay_private(self):
        request = self.site / 'reader/agent.json'
        call = core.read(request)['record']
        reply, draft = self.root / 'reply.json', self.root / 'draft.json'
        reply.write_bytes(core.encode(dict(request_sha256=core.sha(request.read_bytes()), record_id=call['id'],
            support=call['line'], draft=dict(question='Does the process start?', test_input=PRIVATE,
            expected='The process starts.', control='Try an empty argument.', open='What if it is absent?'))))
        cmd = ('projects', 'proposal', '--report', self.site / 'reader/report.json', '--request', request,
               '--response', reply, '--out', draft)
        result = core.decode(self.cli(*cmd, status=0))
        self.assertEqual(result['publication'], 'withheld')
        self.assertTrue(PRIVATE.encode() in draft.read_bytes())
        self.assertEqual(result['sha256'], core.sha(draft.read_bytes()))
        self.cli(*cmd)  # existing output
        reply.unlink()
        self.cli(*cmd)  # missing private input
        self.cli('projects', 'check', '--registry', self.registry, '--site', self.site, status=0)
        for raw in core._read_tree(self.site, project_site.FORMAT).values():
            self.screen(raw)

    def test_malformed_records_and_rejected_agent_replies_never_echo_input(self):
        bad = self.root / 'bad.json'
        bad.write_text('{"%s":1,"%s":2}' % (TOKEN, TOKEN))
        args = ['--registry', self.registry, '--git', self.root, '--project', 'reader']
        self.cli('projects', 'request', '--report', bad, '--out', self.root / 'packet')
        self.cli('behavior', 'propose', *args, '--request', bad, '--reply', bad, '--out', self.root / 'draft')
        self.cli('projects', 'proposal', '--report', self.site / 'reader/report.json',
                 '--request', self.site / 'reader/agent.json', '--response', bad, '--out', self.root / 'draft')
        self.cli('behavior', 'candidates', *args)  # local directory is not a repository
        for action in ('projects', 'behavior'):
            self.cli(action, 'verify', *args, '--report', bad)
        plans = self.root / 'plans'
        plans.mkdir()
        (plans / 'reader.json').write_bytes(core.encode(self.plan))
        receipt = self.root / 'rejected.html'
        self.cli('projects', 'verify-answer', *args, '--plans', plans, '--report', bad,
                 '--id', 'a'*64, '--html', receipt)
        self.screen(receipt.read_bytes())

    def test_identity_rejection_does_not_echo_untrusted_fields(self):
        report = self.reports['reader']
        path = self.root / 'mismatched.json'
        args = ['projects', 'verify', '--report', path, '--project', 'reader',
                '--registry', self.registry, '--git', self.root]
        path.write_bytes(core.encode(dict(report, project=dict(report['project'], name=PRIVATE))))
        self.assertEqual(core.decode(self.cli(*args))['registry'], 'mismatch')
        origin = dict(report['origin'], repo='example/' + PRIVATE)
        generator = dict(report['generator'], repo=origin['repo'])
        path.write_bytes(core.encode(dict(report, origin=origin, generator=generator)))
        result = core.decode(self.cli(*args, '--publication', 'example/guide@123.3'))
        self.assertEqual(result['publication_check'], 'mismatch')

    def test_screen_rejects_credential_shapes_and_local_paths_without_echo(self):
        for value in (TOKEN, 'Authorization: Bearer ' + PRIVATE, f'https://user:{PRIVATE}@example.invalid/',
                      '/home/' + PRIVATE + '/draft'):
            with self.assertRaises(ValueError) as caught:
                check(value.encode())
            self.screen(str(caught.exception).encode())
