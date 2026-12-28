from copy import deepcopy
import hashlib
from unittest import TestCase
from unittest.mock import patch

from portal import project_agent as agent
from portal.core import decode, encode, sha


class ProjectAgent(TestCase):
    def setUp(self):
        project = dict(id='sample', repo='team/sample', name='Sample', tag='v2',
                       commit='a'*40, roots=['src'])
        call = dict(id='f'*64, path='src/my #1%.py', blob='b'*40, language='python',
                    line=1, end=3, column=1, symbol='socket.create_connection',
                    function='open_channel', category='network', rule='py.socket',
                    span_sha256='d'*64, observation=None)
        matched = dict(call, id='0'*64, line=4, end=4,
                       observation=dict(id='sample', claim='Syntax only', method='Check', limit='Scope'))
        self.report = dict(project=project, release=dict(commit=project['commit'], calls=[
            matched, dict(call, id='1'*64, category='logging'), call]),
            branch=dict(commit='e'*40, calls=[dict(call, id='2'*64)]))
        self.packet = agent.request(self.report)
        self.reply = dict(request_sha256=sha(encode(self.packet)), record_id=call['id'], support=2,
                          draft=dict(question='When is the connection requested?',
                                     test_input='Ask a fake service to accept a test session.',
                                     expected='One request should reach the fake service.',
                                     control='Cancel the session first and expect zero requests.',
                                     open='How does the caller respond to a timeout?'))

    def test_deterministic_priority_and_selection(self):
        self.assertEqual(self.packet['record']['id'], 'f'*64)
        self.assertEqual(self.packet['url'],
                         'https://github.com/team/sample/blob/'+'a'*40+'/src/my%20%231%25.py#L1-L3')
        self.assertEqual(self.packet['response_shape']['record_id'], 'f'*64)
        self.report['branch'] = {}
        calls = self.report['release']['calls']
        calls.reverse()
        self.assertEqual(agent.request(self.report), self.packet)
        self.assertIsNone(agent.request(self.report,'1'*64)['record']['observation'])
        calls.pop(0)
        self.assertEqual(agent.request(self.report)['record']['id'], '1'*64)
        calls.pop(0)
        self.assertEqual(agent.request(self.report)['record']['id'], '0'*64)
        self.assertEqual(agent.request(self.report), agent.request(self.report, '0'*64))

    def test_release_packet_contains_no_literals_or_source_body(self):
        from portal.project_scan import scan
        source = b'import socket\nsocket.create_connection(("synthetic-private-name", 4455))\n'
        oid = hashlib.sha1(f'blob {len(source)}\0'.encode()+source, usedforsecurity=False).hexdigest()
        self.report['release'] = scan('sample', 'a'*40, [('src/client.py', oid, source, '')])
        packet = agent.request(self.report)
        self.assertEqual(packet['record']['symbol'], 'socket.create_connection')
        self.assertEqual(packet['record']['blob'], oid)
        self.assertNotIn(b'synthetic-private-name', encode(packet))
        self.assertNotIn(b'import socket', encode(packet))

    def test_branch_and_empty_queue(self):
        for ident in ('2'*64, [], '', 'a', False):
            with self.assertRaises(ValueError):
                agent.request(self.report, ident)
        self.report['release']['calls'] = []
        empty = agent.request(self.report)
        self.assertEqual(empty['state'], 'empty')
        self.assertIsNone(empty['response_shape'])
        with self.assertRaises(ValueError):
            agent.check(self.report, empty, self.reply)
        with self.assertRaises(ValueError):
            agent.request(self.report, 'f'*64)

    def test_local_proposal_never_approves_or_runs(self):
        with patch('subprocess.Popen', side_effect=AssertionError), \
             patch('socket.socket', side_effect=AssertionError):
            proposal = agent.check(self.report, decode(encode(self.packet)), self.reply)
        self.assertEqual(proposal['state'], 'pending_review')
        self.assertEqual(proposal['origin'], 'external_unverified')
        self.assertEqual(proposal['proposed_behavior_test'], 'not_run')
        self.assertEqual(proposal['publication'], 'withheld')
        self.assertEqual(proposal['supporting_line'], self.packet['url'].split('#')[0]+'#L2')
        self.assertEqual(proposal['draft'], self.reply['draft'])
        self.assertNotIn('finding', proposal)
        self.assertNotIn('draft', self.packet)
        self.assertEqual(encode(agent.request(self.report)), encode(self.packet))

    def test_reconstruct_before_checking_even_a_rehashed_request(self):
        packet = deepcopy(self.packet)
        packet['record']['symbol'] = 'changed'
        for forged in (packet, dict(self.packet, url='replacement'),
                       dict(self.packet, commit='e'*40), dict(self.packet, instructions='changed')):
            reply = dict(self.reply, request_sha256=sha(encode(forged)))
            with self.assertRaises(ValueError):
                agent.check(self.report, forged, reply)
        self.report['project']['repo'] = 'different/same'
        with self.assertRaises(ValueError):
            agent.check(self.report, self.packet, self.reply)

    def test_bad_citation_control_or_unexpected_output(self):
        draft = self.reply['draft']
        changes = [dict(support=i) for i in (0, 4, 2.0, True, '2')]
        changes += [dict(record_id='1'*64), dict(request_sha256='0'*64), dict(approved=True),
                    dict(draft={}), dict(draft=dict(draft, command='run')),
                    dict(draft=dict(draft, control=draft['test_input'].upper()+'?')),
                    dict(draft=dict(draft, control=draft['expected'].replace(' ', '  ')))]
        changes += [dict(draft=dict(draft, control=text)) for text in
                    (None, 1, 'Missing', 'A'*351, 'Run\ncommand', 'Visit example.org', 'Run $(shell)')]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                agent.check(self.report, self.packet, dict(self.reply, **change))
