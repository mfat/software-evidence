"""The public receipt must reflect reproduced measurements, not either agent's prose."""
from copy import deepcopy
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from portal import agent, agent_behavior, agent_gate, agent_model, agent_queue, agent_verifier
from portal import automatic, c_inventory, generated, py_inventory
from portal.core import BASE, encode, load, sha
from tests.test_agent import DRAFT, ENV, fixture
from tests.test_agent_verifier import REVIEW


def source(key, text):
    scanner, path = ((py_inventory, 'src/sshpilot/request.py') if key == 'sshpilot'
                     else (c_inventory, 'src/flick-helper.c'))
    raw = text.encode()
    calls = scanner.scan(path, text)
    generated.annotate(key, raw, calls)
    row = generated.record(key, load()[0]['projects'][key]['commit'],
                           dict(path=path, blob='b' * 40), calls[0])
    return dict(row, state='unresolved', note=None), [(path, row['blob'], raw, '')]


class AutomaticReceipts(TestCase):
    def setUp(self):
        self.repo = Path('unused')
        self.run_id = agent.origin(ENV)
        self.pin = load()[0]['projects']['sshpilot']
        self.row, self.files = fixture()

    def pair(self, opinion='consistent'):
        key = self.row['project']
        release = dict(commit=self.row['commit'], records=[self.row], queue=[self.row['id']])
        evidence = dict(projects={key: dict(release=release)})
        with patch.object(agent_queue, 'source_files', return_value=self.files):
            ctx = agent_queue.prepare(self.row, self.repo)
            proposal = agent.build(ctx, self.repo, DRAFT, agent_model.DEFAULT, 640, self.run_id,
                                   date(2026, 12, 28), sha(encode(evidence)))
            ctx, packet = agent_verifier.check_input(key, proposal, self.repo, self.run_id, evidence)
            result = agent_verifier.evaluation(ctx, packet, dict(REVIEW, judgment=opinion), 640, self.run_id)
            author, review = encode(proposal), encode(result)
            return agent_gate.check_pair(key, self.repo, self.run_id, evidence, author, review,
                                         sha(author), sha(review))

    def replay(self, item):
        return automatic.replay(item, self.repo, sources=self.files)

    def test_real_pair_to_source_only_and_public_entry(self):
        for opinion in ('consistent', 'revise', 'insufficient'):
            ctx, proposal, report = self.pair(opinion)
            item = automatic.issue(ctx, proposal, report)
            automatic.validate(item, self.run_id)
            self.assertEqual(item['author_sha256'], sha(encode(proposal)))
            self.assertEqual(item['review_sha256'], sha(encode(report)))
            self.assertEqual(self.replay(item), 'source_only')
            entry = automatic.entry(item, self.pin)
            self.assertTrue(entry['current'])
            self.assertFalse(automatic.entry(item, dict(self.pin, commit='0' * 40))['current'])
            self.assertEqual(entry['receipt_sha256'], sha(encode(item)))
            self.assertEqual(entry['behavior'], 'not_run')
            self.assertIsNone(entry['driver'])
            self.assertEqual(entry['advisory'], opinion)
            self.assertEqual(entry['findings'], [report['source_replay']['label'],
                                                 report['second_source_test']['label']])
            for text in (DRAFT['finding'], REVIEW['reason'], DRAFT['expected'], REVIEW['follow_up']):
                self.assertNotIn(text.encode(), encode([item, entry]))

    def test_only_one_available_property_withholds_findings(self):
        self.row, self.files = source('sshpilot', 'def lookup():\n    return urllib.request.urlopen("fake")\n')
        item = automatic.issue(*self.pair())
        self.assertEqual(item['decision'], 'single')
        self.assertEqual(len(item['checks']), 1)
        self.assertEqual(self.replay(item), 'withheld')
        self.assertEqual(automatic.entry(item, self.pin)['findings'], [])
        with self.assertRaises(ValueError):
            automatic.validate(dict(item, decision='structure'))

    def test_c_fixture_cannot_gain_behavior_credit_from_agreement(self):
        self.row, self.files = source('flickterm', 'void show (void) {\n'
            ' gtk_uri_launcher_launch (launcher, window, NULL, NULL, NULL);\n}\n')
        item = automatic.issue(*self.pair())
        self.assertEqual(item['advisory'], 'consistent')
        self.assertEqual(self.replay(item), 'source_only')
        with self.assertRaises(ValueError):
            automatic.validate(dict(item, decision='measured', behavior='pass', driver_sha256='a' * 64))

    def test_control_must_discriminate_and_both_properties_must_be_distinct(self):
        ctx, author, report = self.pair()
        for edit in ('duplicate', 'unchanged', 'failed'):
            altered = deepcopy(report)
            second = altered['second_source_test']
            if edit == 'duplicate':
                altered['second_source_test'] = report['source_replay']
            elif edit == 'unchanged':
                second['control']['observed'] = second['property']['equals']
            else:
                second['results']['control'] = 'fail'
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                automatic.issue(ctx, author, altered)
        item = automatic.issue(ctx, author, report)
        first, second = item['checks']
        for key in ('choice', 'sha256'):
            with self.assertRaises(ValueError):
                automatic.validate(dict(item, checks=[first, dict(second, **{key: first[key]})]))

    def test_altered_plain_text_and_check_digests_fail_replay(self):
        original = automatic.issue(*self.pair())
        for field, value in [('label', 'The service always returns a safe response.'),
                             ('control', 'The application rejected all connections.'),
                             ('sha256', 'a' * 64), ('line', 17)]:
            item = deepcopy(original)
            item['checks'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.replay(item)
        with self.assertRaises(ValueError):
            self.replay(dict(original, filesha256='a' * 64))

    def test_invalid_labels_promotions_and_run_are_rejected(self):
        original = automatic.issue(*self.pair())
        for label in ('', 'x' * 769, 'See https://example.invalid', 'New\nline', '<script>alert(1)</script>'):
            item = deepcopy(original)
            item['checks'][1]['label'] = label
            with self.subTest(label=label), self.assertRaises(ValueError):
                automatic.entry(item, self.pin)
        for edit in (dict(decision='measured'), dict(advisory='approved'), dict(behavior='pass'),
                     dict(extra='model prose'), dict(review_sha256=original['author_sha256'])):
            with self.assertRaises(ValueError):
                automatic.validate(dict(original, **edit))
        with self.assertRaises(ValueError):
            automatic.validate(original, dict(self.run_id, attempt=2))

    def test_absent_or_mismatched_pairs_have_no_claims(self):
        for reason in ('incomplete', 'mismatch'):
            item = automatic.base('sshpilot', self.row, self.run_id, '2026-12-28', reason)
            self.assertEqual(self.replay(item), 'withheld')
            self.assertEqual(automatic.entry(item, self.pin)['findings'], [])
            with self.assertRaises(ValueError):
                automatic.validate(dict(item, advisory='consistent'))

    def test_only_pinned_driver_interpretation_can_publish_measured_facts(self):
        # Simulate a reviewed adapter on a toy source. No app or subprocess runs.
        adapter = next(a for a in agent_behavior.ADAPTERS.values() if a['record']['project'] == 'sshpilot')
        synthetic = dict(adapter, record={k: self.row[k] for k in adapter['record']},
                         filesha256=sha(self.files[0][2]))
        driver = adapter['driver']
        digest = sha((BASE / driver).read_bytes())
        with patch.dict(agent_behavior.ADAPTERS, {self.row['id']: synthetic}):
            for outcome, stamp, expected in [('pass', digest, 'behavior'), ('pass', '0' * 64, 'withheld'),
                                             ('error', digest, 'withheld'), ('fail', digest, 'withheld')]:
                result = dict(outcome=outcome, drivers={driver: stamp}, method='Fake method', limit='Fake limit')
                with patch.object(agent_behavior, 'run', return_value=result):
                    item = automatic.issue(*self.pair('revise'))
                    self.assertEqual(self.replay(item), expected)
                    published = automatic.entry(item, self.pin)
                    if expected == 'behavior':
                        self.assertTrue(any('HEAD' in text for text in published['findings']))
                        self.assertNotIn('Fake method', str(published))
                        self.assertEqual(published['limit'], adapter['limit'])
                        with patch.object(agent_behavior, 'run', return_value=dict(result, outcome='fail')):
                            with self.assertRaises(ValueError):
                                self.replay(item)
                    else:
                        self.assertEqual(published['findings'], [])
