"""Migrations must preserve exactly the original receipts and selection boundaries."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from portal import agent, agent_behavior, agent_queue, automatic, automatic_runner, historical
from portal.core import BASE, encode, load, sha
from tests.test_agent import ENV
from tests.test_agent_queue import catalog, publication


class PublishedQueue(TestCase):
    def setUp(self):
        self.env = dict(ENV, GITHUB_EVENT_NAME='push')
        old = publication()
        old['projects']['flickterm'].update(tag='v0.0.1',
            release=dict(commit='3'*40, records=[], queue=[]))
        self.stale = encode(old)
        self.fresh = encode(publication())

    def test_main_push_waits_for_exact_pins_before_selection(self):
        replies = [catalog(self.stale), self.stale, catalog(self.fresh), self.fresh]
        with patch.dict(os.environ, self.env), patch.object(agent_queue, '_get', side_effect=replies), \
                patch.object(agent_queue.time, 'sleep') as sleep, redirect_stdout(StringIO()):
            self.assertEqual(agent_queue.live_queue(), publication())
            sleep.assert_called_once_with(8)

    def test_backoff_is_bounded_and_only_for_valid_older_publications(self):
        for event, altered, waiting in [('push', False, True), ('schedule', False, False), ('push', True, False)]:
            replies = [catalog(self.stale), self.stale + (b' ' if altered else b'')] * 10
            with self.subTest(event=event, altered=altered), \
                    patch.dict(os.environ, dict(self.env, GITHUB_EVENT_NAME=event)), \
                    patch.object(agent_queue, '_get', side_effect=replies), \
                    patch.object(agent_queue.time, 'sleep') as sleep, redirect_stdout(StringIO()):
                with self.assertRaises(ValueError):
                    agent_queue.live_queue()
                self.assertEqual(sleep.called, waiting)
                self.assertLessEqual(sum(c.args[0] for c in sleep.call_args_list), 330)


class FrozenReceipts(TestCase):
    def setUp(self):
        # Original withheld attempt. No source text or model output is needed.
        self.ident = '65d9dd927736f7e1fdb66d9c58f61a23255d6f83ef9430d3237b89f63cb595c4'
        self.driver = historical.ADAPTERS[self.ident]
        record = dict(self.driver['record'], id=self.ident, end=153, column=7, rule=None,
                      function='on_details_response', symbol='gtk_uri_launcher_launch',
                      topic='process', observation=None,
                      span_sha256='667ccdc7456b2bd00ce6db5dfaad35fa52186a7b3be529ac47214be85fff9edd')
        self.run = dict(repo=agent.REPO, run=52357299996, attempt=1,
                        revision='15391f8408138ec900822ce54161254d5a48a2a2')
        self.row = automatic.base('flickterm', record, self.run, '2026-12-28', 'incomplete')
        self.row['tag'] = 'v0.1.13'
        self.data = load()[0]
        self.pin = self.data['projects']['flickterm']
        self.pin.update(tag='v9.0', commit='7'*40)

    def test_digest_pinned_history_never_qualifies_as_a_new_measurement(self):
        self.assertIn(sha(encode(self.row)), historical.FROZEN)
        with patch.object(automatic, 'load', return_value=(self.data, {})):
            entry = automatic.entry(self.row, self.pin)
            self.assertFalse(entry['current'])
            self.assertEqual(entry['status'], 'withheld')
            with self.assertRaises(ValueError):
                automatic.validate(self.row, self.run)
            for edit in [dict(day='2026-12-29'), dict(run=7), dict(tag='v9.0')]:
                with self.assertRaises(ValueError):
                    automatic.validate(dict(self.row, **edit))

    def test_history_reads_original_objects_and_rejects_missing_code(self):
        root = Path('unused')
        with patch.object(automatic, 'load', return_value=(self.data, {})), \
                patch.object(automatic_runner, 'source_files', return_value=[]) as source, \
                patch.object(agent_behavior, '_exercise') as run:
            with self.assertRaises(ValueError):
                automatic_runner.replay_all([self.row], dict(flickterm=root), self.data)
            source.assert_called_once_with(root, self.row['record']['commit'], 'flickterm')
            run.assert_not_called()

    def test_older_driver_is_pinned_and_checked_before_invocation(self):
        self.assertEqual(sha((BASE / self.driver['driver']).read_bytes()), self.driver['driver_sha256'])
        context = dict(record=self.row['record'], filesha256=self.driver['filesha256'])
        altered = dict(self.driver, driver_sha256='d'*64)
        with patch.object(agent_behavior, '_exercise') as run:
            self.assertEqual(agent_behavior._run_adapter(context, Path('unused'), altered)['outcome'], 'error')
            run.assert_not_called()

    def test_missing_receipts_stop_publication_before_fetch(self):
        with patch.object(automatic_runner.automatic_archive, 'read_archive', return_value=('1'*40, [])), \
                patch.object(automatic_runner, 'repositories') as fetch:
            with self.assertRaises(ValueError):
                automatic_runner.verify_history(dict(ENV, GITHUB_JOB='probes'))
            fetch.assert_not_called()
