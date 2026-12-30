"""The retained rehearsal must never count missing events or inconsistent receipts."""
import json
from unittest import TestCase

from evidence.replay_5b import ROOT, replay


class RehearsalRecord(TestCase):
    def setUp(self):
        self.record = json.loads((ROOT / 'evidence/milestone-5b.json').read_bytes())
        self.runs = self.record['publications']
        self.push = self.runs['push']

    def test_saved_inventories(self):
        result = replay(self.record)
        self.assertEqual(result['public_files'], {'push': 199, 'workflow_dispatch': 199, 'schedule': 199})
        self.assertEqual(result['pending'], [])
        self.assertEqual(result['status'], 'passed')

    def test_missing_schedule_cannot_pass(self):
        del self.runs['schedule']
        with self.assertRaisesRegex(ValueError, 'pending'):
            replay(self.record)

    def test_push_alone_is_incomplete(self):
        self.record.update(publications={'push': self.push},
                           pending=['workflow_dispatch', 'schedule'], status='open')
        self.assertEqual(replay(self.record)['status'], 'open')
        self.record.update(status='passed', pending=[])
        with self.assertRaisesRegex(ValueError, 'pending'):
            replay(self.record)

    def test_relabelled_push(self):
        self.record.update(publications=dict.fromkeys(('push', 'workflow_dispatch', 'schedule'),
                                                     self.push), pending=[], status='passed')
        with self.assertRaisesRegex(ValueError, 'Repeated run'):
            replay(self.record)

    def test_failed_recovery(self):
        next(j for j in self.push['jobs'] if j['name'].startswith('Restore both'))['conclusion'] = 'failure'
        with self.assertRaisesRegex(ValueError, 'Incomplete publication'):
            replay(self.record)

    def test_wrong_live_count(self):
        self.push['verified']['public_files'] -= 1
        with self.assertRaisesRegex(ValueError, 'Live receipt'):
            replay(self.record)

    def test_changed_pin(self):
        self.push['predeploy_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'manifest'):
            replay(self.record)
