"""Receipt handoff uses local replay, never a model's opinion or an artifact alone."""
from copy import deepcopy
from datetime import date
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from portal import agent, agent_behavior, agent_gate as gate, agent_model, agent_queue, agent_verifier
from portal.core import encode, sha
from tests.test_agent import DRAFT, ENV, fixture
from tests.test_agent_verifier import REVIEW


class AgentGate(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        row, files = fixture()
        reader = patch.object(agent_queue, 'source_files', return_value=files)
        reader.start()
        self.addCleanup(reader.stop)
        release = dict(commit=row['commit'], records=[row], queue=[row['id']])
        self.evidence = dict(projects={'sshpilot': dict(release=release)})
        self.workflow = agent.origin(ENV)
        self.context = agent_queue.prepare(row, self.repo)
        self.build_pair()

    def build_pair(self, judgment='consistent', cap=640):
        self.author = agent.build(self.context, self.repo, DRAFT, agent_model.DEFAULT, 640,
                                  self.workflow, date(2026, 12, 28), sha(encode(self.evidence)))
        context, packet = agent_verifier.check_input('sshpilot', self.author, self.repo,
                                                     self.workflow, self.evidence)
        self.review = agent_verifier.evaluation(context, packet, dict(REVIEW, judgment=judgment),
                                                cap, self.workflow)

    def check(self, **changes):
        author, review = encode(self.author), encode(self.review)
        options = dict(key='sshpilot', repo=self.repo, run=self.workflow, evidence=self.evidence,
                       author=author, review=review, author_digest=sha(author), review_digest=sha(review))
        return gate.check_pair(**{**options, **changes})

    def test_reproduces_all_opinions_even_after_publication_metadata_changes(self):
        for judgment in ('consistent', 'revise', 'insufficient'):
            self.build_pair(judgment)
            received = dict(self.evidence, newer_observation=True)
            self.assertEqual(self.check(evidence=received), (self.context, self.author, self.review))
            self.assertEqual(self.review['publication'], 'withheld')
            self.assertEqual(self.review['behavior_replay']['outcome'], 'not_run')

    def test_failed_behavior_is_preserved_only_when_reproduced(self):
        for outcome in ('fail', 'error'):
            result = dict(self.author['reviewed_behavior'], outcome=outcome)
            with patch.object(agent_behavior, 'run', return_value=result):
                self.build_pair()
                self.assertEqual(self.check()[2]['behavior_replay']['outcome'], outcome)
            with self.assertRaises(ValueError):
                self.check()

    def test_modified_values_rejected_even_after_rehashing(self):
        for part, field, value in [
                ('reviewed_behavior', 'outcome', 'pass'), ('source_test', 'control', {}),
                ('model', 'name', agent_verifier.NAME), ('model', 'weights_sha256', 'c' * 64)]:
            author = deepcopy(self.author)
            author[part][field] = value
            raw = encode(author)
            review = encode(dict(self.review, proposal_sha256=sha(raw)))
            with self.subTest(part=part, field=field), self.assertRaises(ValueError):
                self.check(author=raw, author_digest=sha(raw), review=review, review_digest=sha(review))
        for part, field, value in [
                ('behavior_replay', 'outcome', 'pass'), ('source_replay', 'results', {}),
                ('second_source_test', 'control', {}), ('model', 'name', agent_model.DEFAULT),
                ('model', 'grammar_sha256', 'd' * 64), ('review', 'judgment', 'approved')]:
            review = deepcopy(self.review)
            review[part][field] = value
            raw = encode(review)
            with self.subTest(part=part, field=field), self.assertRaises(ValueError):
                self.check(review=raw, review_digest=sha(raw))

    def test_stale_record_workflow_and_different_token_caps(self):
        for edit in (dict(run=97), dict(attempt=3), dict(revision='a' * 40)):
            with self.assertRaises(ValueError):
                self.check(run=dict(self.workflow, **edit))
        with self.assertRaises(ValueError):
            self.check(key='flickterm')
        self.build_pair(cap=512)  # Valid hosted report, but mismatched author budget.
        with self.assertRaises(ValueError):
            self.check()
        self.build_pair()
        self.evidence['projects']['sshpilot']['release']['queue'].clear()
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_digests_noncanonical_extra_and_external_fields(self):
        for edit in (dict(author_digest='0' * 64), dict(review_digest='0' * 64),
                     dict(author=encode(self.review)), dict(review=encode(self.author))):
            with self.assertRaises(ValueError):
                self.check(**edit)
        for raw in (encode(self.review) + b' ', b'{', b'x' * 65537,
                    encode(dict(self.review, extra=True)), encode(dict(self.review, origin='external_unverified')),
                    encode(dict(self.review, workflow=dict(self.workflow, attempt=True)))):
            with self.assertRaises(ValueError):
                self.check(review=raw, review_digest=sha(raw))

    @skipUnless(os.name == 'posix', 'Hosted runner is Linux')
    def test_fixed_filenames_missing_hashes_and_symlinks(self):
        env = {}
        for role, item in [('author', self.author), ('review', self.review)]:
            folder = self.repo / (role + '-artifact')
            folder.mkdir()
            path = folder / 'sshpilot.json'
            path.write_bytes(encode(item))
            env[role.upper() + '_SSHPILOT'] = sha(encode(item))
        args = ('sshpilot', self.repo, self.workflow, self.evidence)
        with patch.object(gate, 'BASE', self.repo):
            self.assertEqual(gate.load_pair(*args, env), self.check())
            with self.assertRaises(ValueError):
                gate.load_pair(*args, {})
            path.unlink()
            with self.assertRaises(ValueError):
                gate.load_pair(*args, env)
            other = self.repo / 'other.json'
            other.write_bytes(encode(self.review))
            path.symlink_to(other)
            with self.assertRaises(ValueError):
                gate.load_pair(*args, env)
            path.unlink()
            path.write_bytes(encode(self.review))
            folder.rename(self.repo / 'original')
            folder.symlink_to(self.repo / 'original', target_is_directory=True)
            with self.assertRaises(ValueError):
                gate.load_pair(*args, env)
