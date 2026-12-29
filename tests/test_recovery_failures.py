"""A failure drill must fail if any rejected input is accidentally accepted."""
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, projects, refresh
from portal.core import encode, sha
from tools import recovery_failures as drill


class RecoveryFailures(TestCase):
    def test_repeatable_offline_trials_without_executing_the_target(self):
        transport = refresh.github
        with patch.object(refresh, 'build_opener', side_effect=AssertionError('network')), \
             patch.object(behavior, 'execute', side_effect=AssertionError('execution')), \
             patch.object(behavior.sandbox, 'run', side_effect=AssertionError('worker')):
            rows = drill.run()
            self.assertEqual(encode(rows), encode(drill.run()))
        self.assertIs(refresh.github, transport)
        self.assertEqual([r['case'] for r in rows],
                         ['provider_unavailable', 'tag_moved', 'worker_disagreement'])
        for row in rows:
            self.assertEqual(set(row), {'case', 'check', 'rejected', 'control_passed'})
            self.assertIs(row['control_passed'], True)
            self.assertIs(row['rejected'], True)
            self.assertTrue(row['check'].isprintable())

    def test_controls_must_succeed_and_stop_at_the_expected_gate(self):
        with patch.object(projects, 'observe', side_effect=ValueError('outage from first request')), \
             self.assertRaisesRegex(ValueError, 'outage from first request'):
            drill.run()
        with patch.object(projects, 'verify', side_effect=[
                dict(verification=dict(source_replay='match')), ValueError('unrelated')]), \
             self.assertRaisesRegex(ValueError, 'Unexpected failure during tag_moved'):
            drill.run()

    def test_bypassing_any_gate_fails_the_drill(self):
        agreed = behavior.agreed

        def discard_replay(plans, origin, raw, digest, **kw):
            return agreed(plans, origin, raw, sha(raw), **kw)

        def cached(pin):
            return dict(commit=pin['commit'], latest_commit=pin['commit'])

        for case, bypass in [
            ('provider_unavailable', patch.object(projects, 'observe', cached)),
            ('tag_moved', patch.object(projects, 'verify', return_value=dict(verification=dict(source_replay='match')))),
            ('worker_disagreement', patch.object(behavior, 'agreed', discard_replay)),
        ]:
            with self.subTest(case=case), bypass, self.assertRaisesRegex(ValueError, 'accepted during ' + case):
                drill.run()
