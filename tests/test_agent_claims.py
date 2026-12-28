"""Hosted authors choose evidence. Replay and publication reconstruct each statement."""
from contextlib import nullcontext, redirect_stdout
from copy import deepcopy
from datetime import date
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import agent, agent_behavior, agent_claims, agent_gate, agent_model
from portal import agent_protocol, agent_queue, agent_tests, agent_verifier, automatic
from portal.core import encode, load, read, sha
from tests.test_agent import DRAFT, ENV, fixture
from tests.test_agent_verifier import REVIEW


def selection(number=1):
    return dict(choice=1, observation=number, **{k: DRAFT[k] for k in agent_model.IDEAS})


class HostedClaims(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.run_id = agent.origin(ENV)
        self.pin = load()[0]['projects']['sshpilot']
        row, files = fixture()
        self.enterContext(patch.object(agent_queue, 'source_files', return_value=files))
        self.enterContext(patch.object(agent_behavior, 'source_files', return_value=files))
        self.context = agent_queue.prepare(row, self.root)
        self.options = agent_tests.options(self.context)
        release = dict(commit=row['commit'], records=[row], queue=[row['id']])
        self.evidence = dict(projects=dict(sshpilot=dict(release=release),
                                           flickterm=dict(release=dict(records=[], queue=[]))))
        # Exercise the release binding and driver digest logic with a synthetic source.
        # No real process runs and no model weights are needed.
        adapter = next(v for v in agent_behavior.ADAPTERS.values()
                       if v['driver'] == 'probes/agent_registry.py')
        simulated = dict(adapter, record={k:row[k] for k in adapter['record']},
                         filesha256=sha(files[0][2]))
        self.enterContext(patch.dict(agent_behavior.ADAPTERS, {row['id']:simulated}))
        self.launch = self.enterContext(patch.object(agent_behavior, '_exercise', return_value='pass'))

    def pair(self, number=1, opinion='consistent'):
        author = agent.build(self.context, self.root, selection(number), agent_model.DEFAULT,
                             640, self.run_id, date(2026, 12, 28), sha(encode(self.evidence)))
        context, packet = agent_verifier.check_input('sshpilot', author, self.root,
                                                     self.run_id, self.evidence)
        report = agent_verifier.evaluation(context, packet, dict(REVIEW, judgment=opinion),
                                           640, self.run_id)
        return author, report

    def gate(self, author, review):
        # Rehash even edited artifacts to ensure inner replay catches tampering.
        a, b = encode(author), encode(review)
        return agent_gate.check_pair('sshpilot', self.root, self.run_id, self.evidence,
                                     a, b, sha(a), sha(b))

    def test_reviewer_sees_exact_answer_beside_question_and_separate_experiment(self):
        for outcome in ['pass','not_run']:
            with self.subTest(outcome=outcome), (patch.dict(agent_behavior.ADAPTERS, {}, clear=True)
                    if outcome=='not_run' else nullcontext()):
                author, _ = self.pair()
                packet = agent_protocol.request(self.context,author,self.root)
                prompt, _ = agent_verifier.inputs(packet)
                body = json.loads(prompt.split('<|user|>')[1].split('<|end|>')[0])
                pair = body['draft_to_check']
                self.assertEqual(pair['question'],author['draft']['question'])
                self.assertEqual(pair['finding'],author['claim']['text'])
                self.assertEqual(pair['kind'],author['claim']['kind'])
                self.assertEqual(pair['limit'],author['draft']['limit'])
                self.assertNotIn('expected',pair)
                self.assertEqual(body['suggested_experiment_not_run']['expected'],author['draft']['expected'])
                self.assertEqual(body['independently_replayed']['outcome'],outcome)
                packet['proposal']['draft']['finding'] = 'Different answer'
                with self.assertRaises(ValueError):
                    agent_verifier.inputs(packet)

    def test_investigate_measures_once_before_inference(self):
        events = []
        exercise = agent_tests.exercise

        def source(ctx, choice):
            test = exercise(ctx, choice)
            events.append(choice)
            return test

        def draw(engine, prompt, grammar, tokens, *, retry):
            self.assertEqual(events, [o['id'] for o in self.options] + ['behavior'])
            events.append('author')
            payload = json.loads(prompt.split('<|im_start|>user\n')[1].split('<|im_end|>')[0])
            self.assertEqual(payload['behavior_status'], 'pass')
            self.assertEqual(payload['checked_source'], [[o['id'],o['label']] for o in self.options])
            self.assertIn('HEAD', payload['observations'][0][1])
            self.assertIn('timeout', payload['observations'][1][1])
            self.assertIn('observation ::= "1" | "2"', grammar)
            for key in ('support', 'finding', 'limit'):
                self.assertNotIn(key, grammar)
            return selection(2)

        self.launch.side_effect = lambda *args: events.append('behavior') or 'pass'
        env = dict(ENV, GITHUB_STEP_SUMMARY=str(self.root/'summary'))
        roots = dict.fromkeys(agent.KEYS, self.root)
        with patch.dict(os.environ, env, clear=True), patch.object(agent, 'BASE', self.root), \
                patch.object(agent_queue, 'live_queue', return_value=self.evidence), \
                patch.object(agent, 'repositories', return_value=nullcontext(roots)), \
                patch.object(agent_tests, 'exercise', side_effect=source), \
                patch.object(agent_model, 'provision', return_value=()), \
                patch.object(agent_model, 'complete', side_effect=draw), redirect_stdout(StringIO()):
            self.assertEqual(agent.investigate(), 0)
        self.assertEqual(events, [o['id'] for o in self.options] + ['behavior','author'])
        author = read(self.root/'review-output/sshpilot.json')
        self.assertEqual(author['draft']['finding'], author['claim']['text'])
        self.assertIn('timeout', author['claim']['text'])
        self.assertEqual(author['draft']['limit'], author['reviewed_behavior']['limit'])
        self.assertEqual(author['proposed_behavior_test'], 'not_run')

    def test_hosted_reply_rejects_unsupported_choices_and_model_written_facts(self):
        for edit in [dict(choice=True), dict(observation=True), dict(observation=0),
                     dict(observation=3), dict(observation='1'), dict(finding=DRAFT['finding']),
                     dict(support=2), dict(limit=DRAFT['limit']), dict(control=DRAFT['expected'])]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                agent_model.validate_selection(dict(selection(), **edit), [1,2], [1,2])
        evidence = agent_claims.measure(self.context, self.root, self.options)
        with patch.object(agent_model, 'complete', side_effect=[DRAFT, selection()]) as draw, \
                redirect_stdout(StringIO()):
            self.assertEqual(agent_model.infer((), self.context, self.options, 640, evidence),
                             selection())
        self.assertEqual(draw.call_count, 2)
        self.launch.assert_called_once()

    def test_inconclusive_source_control_never_produces_observations(self):
        test = agent_tests.exercise(self.context, 1)
        test['control']['observed'] = test['property']['equals']
        with patch.object(agent_tests, 'exercise', return_value=test), self.assertRaises(ValueError):
            agent_claims.measure(self.context, self.root, self.options)
        self.launch.assert_not_called()

    def test_hosted_replay_rejects_edited_statements_and_citations(self):
        for supported in (True, False):
            with self.subTest(supported=supported), patch.dict(agent_behavior.ADAPTERS,
                                                               {}, clear=not supported):
                author, review = self.pair()
                self.gate(author, review)
                for field, key, value in [('claim','text','The operation reached the desktop.'),
                                          ('claim','id','a'*64), ('claim','line',12),
                                          ('draft','observation',2), ('draft','support',8),
                                          ('draft','finding',DRAFT['finding']),
                                          ('draft','limit',DRAFT['limit'])]:
                    altered = deepcopy(author)
                    altered[field][key] = value
                    with self.subTest(field=field, key=key), self.assertRaises(ValueError):
                        self.gate(altered, dict(review, proposal_sha256=sha(encode(altered))))
                bad = dict(review, citation='0'*64)
                with self.assertRaises(ValueError):
                    self.gate(author, bad)
                with self.assertRaises(ValueError):
                    automatic.issue(self.context, author, bad)

    def test_cited_behavior_survives_disagreement_and_rejects_unbound_receipts(self):
        observed = []
        for opinion in ('consistent','revise','insufficient'):
            author, report = self.pair(2, opinion)
            receipt = automatic.issue(*self.gate(author, report))
            automatic.validate(receipt, self.run_id)
            self.assertEqual(receipt['schema'], automatic.CITED)
            self.assertEqual(receipt['citation'], receipt['claims'][1])
            self.assertEqual(receipt['citation'], author['claim']['id'])
            self.assertEqual(automatic.replay(receipt, self.root), 'behavior')
            public = automatic.entry(receipt, self.pin)
            self.assertEqual(public['advisory'], opinion)
            self.assertEqual([c['cited'] for c in public['claims']], [False, True])
            self.assertEqual([c['text'] for c in public['claims']], public['findings'])
            self.assertNotIn(DRAFT['open'].encode(), encode(public))
            observed.append(public['claims'])
        self.assertEqual(observed, [observed[0]]*3)
        for edit in [dict(citation=receipt['claims'][0]), dict(selection=True), dict(selection=1),
                     dict(citation='f'*64), dict(claims=list(reversed(receipt['claims']))),
                     dict(claims=receipt['claims'][:1]),dict(filesha256='1'*64),
                     dict(driver_sha256='9'*64), dict(decision='structure')]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                automatic.validate(dict(receipt, **edit), self.run_id)
        old = {k:receipt[k] for k in automatic.FIELDS}
        old['schema'] = automatic.SCHEMA
        with self.assertRaises(ValueError):
            automatic.validate(old, self.run_id)

    def test_source_only_statement_cannot_be_replaced_with_secondary_check(self):
        with patch.dict(agent_behavior.ADAPTERS, {}, clear=True):
            author, report = self.pair()
            receipt = automatic.issue(*self.gate(author, report))
            self.assertEqual(receipt['schema'], automatic.CITED)
            self.assertEqual(automatic.replay(receipt, self.root), 'source_only')
            self.assertEqual(author['claim']['kind'], 'source')
            self.assertEqual(author['draft']['finding'], author['source_test']['label'])
            self.assertEqual(author['draft']['limit'], agent_tests.SCOPE)
            self.assertEqual(receipt['citation'], receipt['claims'][0])
            with self.assertRaises(ValueError):
                automatic.validate(dict(receipt, citation=receipt['claims'][1]), self.run_id)
            self.launch.assert_not_called()

    def test_failed_behavior_cannot_publish_even_a_source_claim(self):
        for outcome in ('fail','error'):
            self.launch.return_value = outcome
            author, report = self.pair(opinion='consistent')
            self.assertEqual(author['claim']['kind'], 'source')
            item = automatic.issue(*self.gate(author, report))
            self.assertEqual(automatic.replay(item, self.root), 'withheld')
            self.assertEqual(automatic.entry(item, self.pin)['findings'], [])
            self.assertNotIn('claims', item)
            with self.assertRaises(ValueError):
                automatic.validate(dict(item, schema=automatic.CITED, citation=author['claim']['id'],
                                        claims=[author['claim']['id']]), self.run_id)
