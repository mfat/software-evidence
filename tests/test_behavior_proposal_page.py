"""Adopted example pairs remain identifiable alongside the built-in cases."""
from copy import deepcopy
from html import escape
from unittest import TestCase

from portal import behavior_agent as agent
from portal.behavior_page import render
from portal.project_identity import metadata
from portal.core import decode, encode, sha
from tests.test_behavior_page import _Links


def fixture():
    project = dict(id='demo', name='Demo', repo='example/demo', roots=['.'],
                   tag='v1', commit='a'*40)
    target = dict(path='lib/example.py', function='present', contract=agent.CONTRACT,
                  line=9, end=10, blob='c'*40, sha256='1'*64, span_sha256='2'*64,
                  dependencies=[])
    pair = dict(input='padded-alpha', expect='true', control='empty', control_expect='false')
    packet = agent.request(project,target)
    reply = dict(request_sha256=sha(encode(packet)),pairs=[pair])
    group = agent.draft(project,target,packet,reply)['target']
    group['cases'][0]['outcome']='pass'
    group['cases'][1]['outcome']='fail'
    fixed = deepcopy(group)
    del fixed['proposal']
    fixed.update(function='address', contract='web-address', title='Address recognition')
    fixed['cases'][1]['outcome']='pass'
    origin = dict(repo='org/portal',revision='b'*40,run=201,attempt=3)
    image = 'python:slim@sha256:'+'4'*64
    fields = metadata(origin,'2026-12-29T11:53:29+00:00',image=image,expectation='failed')
    return dict(schema='software-evidence/behavior/2',project=project,**fields,
                plan_schema='software-evidence/behavior-plan/1',
                results=[fixed,group], programs={'portal/behavior.py':'3'*64},
                image=image,plan_sha256='5'*64,
                counts={'functions':2,'cases':4,'pass':3,'fail':1,'error':0,'controls':2})


class AgentBehaviorPage(TestCase):
    def test_mixed_page_attaches_the_adopted_request_to_its_function(self):
        data=fixture()
        page=render(data)
        self.assertEqual(page,render(decode(encode(data))))
        html=page.decode()
        overview,fixed,paired=html.split('<section ')
        self.assertIn('2 cases from adopted agent proposals · 2 cases from fixed templates',overview)
        self.assertIn('identity of the model or reviewer',overview)
        self.assertIn('A fixed runner compares',overview)
        self.assertIn('https://github.com/org/portal/blob/'+'b'*40+'/BEHAVIOR.md',_Links(overview).links)
        for title,group in [('Fixed template',fixed),('Adopted agent proposal',paired)]:
            self.assertIn(title,overview)
            self.assertIn(title,group)
        files=agent.public_files(data)
        self.assertEqual(len(files),2)
        for link,raw in files.items():
            self.assertIn(link,_Links(paired).links)
            self.assertNotIn(link,_Links(fixed).links)
            self.assertIn('<code>'+sha(raw)+'</code>',paired)
        self.assertIn('Agent request SHA-256',paired)
        self.assertIn('Agent reply SHA-256',paired)
        self.assertIn('A control did not pass.',paired)
        self.assertIn('<code>&quot;  AlPhA  &quot;</code>',paired)
        self.assertIn('<code>&quot;&quot;</code>',paired)
        self.assertEqual(html.count('>Control</span>'),2)
        self.assertEqual(html.count('>Failed</span>'),1)

    def test_local_pairs_remain_inspectable_without_a_hosted_origin(self):
        data=fixture()
        fields=metadata(None,data['observed_at'],image=data['image'],expectation='failed')
        data.update(**fields,results=data['results'][1:],
                    counts={'functions':1,'cases':2,'pass':1,'fail':1,'error':0,'controls':1})
        html=render(data).decode()
        self.assertIn('Local run',html)
        self.assertIn('2 cases from adopted agent proposals · 0 cases from fixed templates',html)
        self.assertTrue(agent.public_files(data).keys()<=set(_Links(html).links))
        self.assertNotIn('BEHAVIOR.md',html)

    def test_template_only_page_has_no_proposal_links_or_labels(self):
        data=fixture()
        data['verification']['expectation']='supported'
        data.update(results=data['results'][:1],
                    counts={'functions':1,'cases':2,'pass':2,'fail':0,'error':0,'controls':1})
        html=render(data).decode()
        for token in ('agent proposal','.request.json','.reply.json','Agent reply','Fixed template'):
            self.assertNotIn(token,html)

    def test_invalid_packet_paths_and_inconsistent_origins_are_rejected(self):
        for change in [dict(request_sha256='../file'),dict(reply_sha256='" onclick="'),
                       dict(pairs=[]),dict(request_sha256=None)]:
            data=fixture()
            data['results'][1]['proposal'].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):
                render(data)
        data=fixture()
        proposal=data['results'][1].pop('proposal')
        with self.assertRaises(ValueError):
            render(data)
        data['results'][0]['proposal']=proposal
        with self.assertRaises(ValueError):
            render(data)
        data=fixture()
        data['results'][1]['cases'].reverse()
        with self.assertRaises(ValueError):
            render(data)

    def test_escaped_labels_and_table_values_preserve_synthetic_input(self):
        data=fixture()
        group=data['results'][1]
        hostile='"><script>bad()</script>'
        group['path']='lib/'+hostile+'.py'
        group['cases'][0]['input']='"  '+hostile+'  "'
        group['proposal']['pairs'][0]['input']='DO_NOT_RENDER_IDS'
        html=render(data).decode()
        self.assertNotIn('script',_Links(html).tags)
        self.assertIn('Agent reply JSON for present in lib/'+escape(hostile)+'.py',html)
        self.assertIn(escape(group['cases'][0]['input']),html)
        self.assertIn('white-space:pre-wrap',html)
        self.assertNotIn('DO_NOT_RENDER_IDS',html)
