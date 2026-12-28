"""File-based local exchanges use no model, workflow credentials or publication path."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import date
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import agent, agent_bridge as bridge, agent_model, agent_queue
from portal.core import encode, read, sha
from tests.test_agent import DRAFT, ENV, fixture


class AgentBridge(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.request = self.root / 'request.json'
        self.response = self.root / 'response.json'
        self.proposal = self.root / 'proposal.json'
        self.row, files = fixture()
        self.release = dict(commit=self.row['commit'], queue=[self.row['id']], records=[self.row])
        evidence = {'projects': {'sshpilot': {'release': self.release}}}
        self.fetch = self.mock(agent_queue, 'live_queue', return_value=evidence)
        self.reader = self.mock(agent_queue, 'source_files', return_value=files)
        for method in ('infer', 'provision'):
            self.mock(agent_model, method, side_effect=AssertionError('No local inference'))
        self.ingest = ('import', '--request', self.request, '--response', self.response, '--out', self.proposal)
        self.replay = ('replay', '--request', self.request, '--proposal', self.proposal)

    def mock(self, target, method, **kwargs):
        stub = patch.object(target, method, **kwargs)
        self.addCleanup(stub.stop)
        return stub.start()

    def call(self, action, *options, project='sshpilot', code=0):
        stdout, stderr = StringIO(), StringIO()
        args = [action, '--project', project, '--git', str(self.root), *map(str, options)]
        with redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(bridge.main(args), code)
        self.assertNotIn('PRIVATE-MARKER', stdout.getvalue() + stderr.getvalue())
        return stdout.getvalue()

    def export(self):
        output = self.call('export', '--id', self.row['id'], '--out', self.request)
        digest = sha(self.request.read_bytes())
        self.assertIn(digest, output)
        self.response.write_bytes(encode(dict(request_sha256=digest, draft=DRAFT)))
        self.fetch.side_effect = AssertionError('A saved request must work offline')

    def test_measured_export_import_review_and_replay_offline(self):
        self.call('export', '--measured', '--id', self.row['id'], '--out', self.request)
        self.fetch.side_effect = AssertionError('Saved packets must work offline')
        packet = read(self.request)
        self.assertTrue(packet['schema'].endswith('/2'))
        self.assertEqual(packet['observations'], [])
        self.assertEqual(packet['behavior']['outcome'], 'not_run')
        draft = dict(choice=1, observation=1, **{k:DRAFT[k] for k in agent_model.IDEAS})
        answer = dict(request_sha256=sha(encode(packet)), draft=draft)
        for edit in [dict(choice=True), dict(observation=True), dict(observation=2),
                     dict(finding='Invented statement'), dict(support=1)]:
            self.response.write_bytes(encode(dict(answer, draft=dict(draft, **edit))))
            self.call(*self.ingest, code=1)
            self.assertFalse(self.proposal.exists())
        self.response.write_bytes(encode(answer))
        self.call(*self.ingest)
        result = read(self.proposal)
        self.assertEqual(result['claim']['id'],packet['source_observations'][0]['id'])
        self.assertEqual(result['draft']['finding'],result['claim']['text'])
        self.assertEqual(result['claim']['kind'],'source')
        self.call(*self.replay)
        self.call('export','--role','verifier','--proposal',self.proposal,
                  '--out',self.root/'review.json')
        result['claim']['text'] = 'Another assertion'
        self.proposal.write_bytes(encode(result))
        self.call(*self.replay, code=1)

    def test_digest_of_modified_measurement_cannot_replace_replay(self):
        self.call('export','--measured','--out',self.request)
        packet = read(self.request)
        packet['source_observations'][0]['text'] = 'A different property'
        self.request.write_bytes(encode(packet))
        draft = dict(choice=1, observation=1, **{k:DRAFT[k] for k in agent_model.IDEAS})
        self.response.write_bytes(encode(dict(request_sha256=sha(encode(packet)),draft=draft)))
        self.call(*self.ingest,code=1)

    def test_author_offline_round_trip(self):
        self.row['reproduce'] = 'PRIVATE-MARKER'
        self.export()
        packet = read(self.request)
        self.assertEqual(packet['role'], 'author')
        self.assertEqual(packet['record']['id'], self.row['id'])
        self.assertNotIn('PRIVATE-MARKER', str(packet))
        self.assertEqual(self.request.read_bytes(), encode(packet))
        self.release['queue'].clear()
        output = self.call(*self.ingest)
        digest = sha(self.proposal.read_bytes())
        self.assertIn(digest, output)
        self.assertIn(digest, self.call(*self.replay))
        self.fetch.assert_called_once()
        if os.name == 'posix':
            for path in (self.request, self.proposal):
                self.assertEqual(path.stat().st_mode & 0o077, 0)
        report = read(self.proposal)
        self.assertEqual(report['origin'], 'external_unverified')
        self.assertNotIn('workflow', report)
        self.assertEqual(report['source_test']['results'], dict(original='pass', control='pass'))
        self.assertEqual(report['reviewed_behavior']['outcome'], 'not_run')
        report['workflow'] = {'run': 999}
        self.proposal.write_bytes(encode(report))
        self.call(*self.replay, code=1)

    def test_verifier_starts_from_saved_proposal_without_queue(self):
        self.export()
        self.call(*self.ingest)
        verifier = self.root / 'verify.json'
        self.call('export', '--role', 'verifier', '--proposal', self.proposal, '--out', verifier)
        packet = read(verifier)
        self.assertEqual(packet['role'], 'verifier')
        self.assertEqual(packet['proposal'], read(self.proposal))
        self.assertEqual(packet['record'], read(self.request)['record'])
        self.call('import', '--request', verifier, '--response', self.response,
                  '--out', self.root / 'invalid.json', code=1)
        review = dict(judgment='insufficient', support=packet['allowed_support_lines'][0],
                      reason='The address is supplied by a caller outside this function.',
                      limitation='The test does not establish the final destination.',
                      follow_up='Which calls supply the address?')
        verdict = self.root / 'verdict.json'
        response = dict(request_sha256=sha(encode(packet)), review=review)
        self.response.write_bytes(encode(response))
        self.call('import', '--request', verifier, '--response', self.response, '--out', verdict)
        self.assertEqual(read(verdict)['review'], review)
        self.assertEqual(read(verdict)['state'], 'pending_review')
        self.assertEqual(read(verdict)['publication'], 'withheld')
        self.call('replay', '--request', verifier, '--proposal', verdict)
        review['judgment'] = 'approved'
        self.response.write_bytes(encode(response))
        self.call('import', '--request', verifier, '--response', self.response,
                  '--out', self.root / 'approved.json', code=1)
        self.call('export', '--role', 'verifier', '--proposal', self.proposal,
                  '--out', self.root / 'wrong.json', project='flickterm', code=1)

    def test_verifier_reproduces_hosted_format_before_export(self):
        context = agent_queue.prepare(self.row, self.root)
        original = agent.build(context, self.root, DRAFT, agent_model.DEFAULT, 640,
                               agent.origin(ENV), date(2026, 12, 28), 'a' * 64)
        self.proposal.write_bytes(encode(original))
        self.call('export', '--role', 'verifier', '--proposal', self.proposal, '--out', self.request)
        self.assertEqual(read(self.request)['proposal'], original)
        original['reviewed_behavior']['outcome'] = 'pass'
        self.proposal.write_bytes(encode(original))
        self.request.unlink()
        self.call('export', '--role', 'verifier', '--proposal', self.proposal,
                  '--out', self.request, code=1)
        self.assertFalse(self.request.exists())
        self.fetch.assert_not_called()

    def test_explicit_id_cannot_bypass_eligibility(self):
        for ident in ('not-an-id', '0' * 64):
            self.call('export', '--id', ident, '--out', self.request, code=1)
        for edit in (dict(investigation={'outcome': 'error'}), dict(note='a-note'),
                     dict(state='source_match'), dict(project='flickterm')):
            with self.subTest(edit=edit), patch.dict(self.row, edit):
                self.call('export', '--id', self.row['id'], '--out', self.request, code=1)
        self.release['queue'].clear()
        self.call('export', '--out', self.request, code=1)
        self.reader.assert_not_called()
        self.assertFalse(self.request.exists())

    def test_input_paths_are_regular_bounded_and_output_is_exclusive(self):
        self.request.write_bytes(b'keep')
        self.call('export', '--out', self.request, code=1)
        self.assertEqual(self.request.read_bytes(), b'keep')
        self.fetch.assert_not_called()
        self.request.unlink()
        self.export()
        for raw in (b'{}' + b' ' * bridge.REPORT_LIMIT, b'{"key":1,"key":2}', b'[]', b'\xff'):
            self.response.write_bytes(raw)
            self.call(*self.ingest, code=1)
        self.response.unlink()
        if os.name == 'posix':
            self.response.symlink_to(self.request)
            self.call(*self.ingest, code=1)
            self.response.unlink()
            os.mkfifo(self.response)
            self.call(*self.ingest, code=1)
        self.assertFalse(self.proposal.exists())
        self.request.write_bytes(b'{}' + b' ' * bridge.REQUEST_LIMIT)
        self.call(*self.ingest, code=1)

    def test_strict_envelope_stale_digest_and_invalid_choices(self):
        self.export()
        response = read(self.response)
        for changes in (dict(request_sha256='0' * 64), dict(command='PRIVATE-MARKER'),
                        dict(draft=dict(DRAFT, extra='PRIVATE-MARKER')),
                        dict(draft=dict(DRAFT, finding='PRIVATE-MARKER https://example.invalid/')),
                        dict(draft=dict(DRAFT, choice=True)), dict(draft=dict(DRAFT, support=999))):
            self.response.write_bytes(encode({**response, **changes}))
            self.call(*self.ingest, code=1)
            self.assertFalse(self.proposal.exists())
        self.response.write_bytes(encode(response))
        self.call(*self.ingest, project='flickterm', code=1)
        self.assertFalse(self.proposal.exists())

    def test_rebinding_edited_packet_cannot_change_git_facts(self):
        self.export()
        original = read(self.request)
        for key, edit in [('filesha256', 'a' * 64), ('project', 'flickterm'),
                          ('role', 'verifier'), ('source', 'PRIVATE-MARKER'),
                          ('extra', 'PRIVATE-MARKER')]:
            changed = deepcopy(original)
            changed[key] = edit
            self.request.write_bytes(encode(changed))
            digest = sha(self.request.read_bytes())
            self.response.write_bytes(encode(dict(request_sha256=digest, draft=DRAFT)))
            self.call(*self.ingest, code=1)
            self.assertFalse(self.proposal.exists())

    def test_invalid_role_flags_are_usage_errors(self):
        for args in [('--role', 'verifier'), ('--proposal', self.proposal),
                     ('--role', 'verifier', '--proposal', self.proposal, '--id', self.row['id'])]:
            with self.assertRaises(SystemExit) as error:
                self.call('export', '--out', self.request, *args)
            self.assertEqual(error.exception.code, 2)
        self.fetch.assert_not_called()
