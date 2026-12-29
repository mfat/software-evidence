"""A local receipt must show the verifier's decision without copying untrusted input."""
from unittest import TestCase

from portal import replay_receipt
from portal.core import decode, encode
from tests.test_behavior_page import _Links


def result(expectation='supported'):
    return dict(reason='match',status=expectation,id='d'*64,sha256='e'*64,
                pin=dict(id='demo',repo='other/demo',name='Demo',tag='release/v2',
                         commit='a'*40,roots=['src']),
                verification=dict(internal_consistency='match',independent_digest='match',
                                  source_replay='match',behavioral_replay='match',
                                  expectation=expectation))


class ReplayReceipt(TestCase):
    def test_reproduced_failures_and_errors_stay_visible(self):
        for status,label,summary in [('failed','Failed','Expectation failed'),
                                     ('error','Run error','Run error'),
                                     ('supported','Supported','Expectation supported')]:
            with self.subTest(status=status):
                data=result(status)
                raw=replay_receipt.render(data)
                self.assertEqual(raw,replay_receipt.render(decode(encode(data))))
                page=raw.decode()
                self.assertIn('Exit code 0',page)
                self.assertIn('Replay matched',page)
                self.assertIn(summary,page)
                for key,value in [('Internal consistency','Match'),('Independent digest','Match'),
                                  ('Source replay','Match'),('Behavioral replay','Match'),
                                  ('Expectation',label)]:
                    self.assertIn(f'<dt>{key}</dt><dd>{value}</dd>',page)
                for field in ('other/demo','release/v2','a'*40,data['id'],data['sha256']):
                    self.assertIn(field,page)

    def test_missing_case_is_rejected_before_replay(self):
        data=dict(reason='missing_case',error='untrusted text',sha256='5'*64,
                  verification=dict(internal_consistency='mismatch',independent_digest='not_supplied',
                                    source_replay='not_run',behavioral_replay='not_run',
                                    expectation='unavailable'))
        page=replay_receipt.render(data).decode()
        for text in ['Missing case','Exit code 1','Not supplied','Mismatch','5'*64,
                     '<dt>Behavioral replay</dt><dd>Not run</dd>',
                     '<dt>Expectation</dt><dd>Unavailable</dd>']:
            self.assertIn(text,page)
        self.assertNotIn('Replay matched',page)
        self.assertNotIn('untrusted text',page)

    def test_unavailable_runner_does_not_count_as_a_reproduced_result(self):
        data=result()
        data.update(reason='replay_unavailable',error='runner unavailable')
        data['verification']['behavioral_replay']='unavailable'
        page=replay_receipt.render(data).decode()
        self.assertIn('Exit code 1',page)
        self.assertIn('<dt>Source replay</dt><dd>Match</dd>',page)
        self.assertIn('<dt>Behavioral replay</dt><dd>Unavailable</dd>',page)
        self.assertNotIn('Replay matched',page)
        self.assertNotIn('Expectation supported',page)

    def test_receipt_stays_offline_and_suppresses_untrusted_text(self):
        marker='/private/example/DO-NOT-PRINT<script>alert("demo")</script>'
        for rejected in (False,True):
            data=result()
            data.update(answer=marker,question=marker,command=marker,cases=[marker])
            data['pin'].update(name=marker,roots=['private/DO-NOT-PRINT'])
            if rejected:
                data.update(reason=marker,error=marker,sha256=marker,id=marker)
                data['pin']['repo']=marker
                data['verification']['internal_consistency']='mismatch'
            page=replay_receipt.render(data).decode()
            self.assertIn("default-src 'none'",page)
            self.assertIn('width=device-width',page)
            self.assertNotIn('DO-NOT-PRINT',page)
            parsed=_Links(page)
            self.assertNotIn('script',parsed.tags)
            self.assertFalse(parsed.links)

    def test_no_matched_receipt_for_conflicting_verdicts(self):
        data=result()
        data['verification']['behavioral_replay']='mismatch'
        with self.assertRaises(ValueError):
            replay_receipt.render(data)
