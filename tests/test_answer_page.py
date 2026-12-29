"""The single-answer page works offline and links each claim to exact evidence."""
from copy import deepcopy
from html import escape
from unittest import TestCase

from portal.answer_page import render
from portal.project_identity import metadata
from portal.core import decode, encode, sha
from tests.test_behavior_page import _Links


def example():
    origin = dict(repo='publisher/guide',revision='a'*40,run=42,attempt=2)
    project = dict(id='demo',name='Sample',repo='other/demo',roots=['.'],tag='v3',commit='b'*40)
    url = 'https://github.com/other/demo/blob/'+'b'*40+'/lib/part%20%231.py#L8-L12'
    source = dict(path='lib/part #1.py',function='enabled',line=8,end=12,blob='c'*40,
                  url=url,sha256='1'*64,span_sha256='2'*64)
    cases = [dict(id='pair-1',input='"  yes  "',expected='true',outcome='pass',control=False),
             dict(id='pair-1-control',input='"off"',expected='false',outcome='pass',control=True)]
    image='python:slim@sha256:'+'6'*64
    fields=metadata(origin,'2026-12-29T11:53:29+00:00',image=image,expectation='supported')
    return dict(schema='software-evidence/answer/2',id='3'*64,project=project,source=source,
                question='What does the function recognize?',answer='It accepted the first input.',
                limit='Other spellings remain untested.',cases=cases,status='supported',**fields,
                plan_sha256='5'*64,image=image,plan_schema='software-evidence/behavior-plan/1',
                replay='python3 -m portal projects verify-answer --project demo --git ../demo '
                       '--report answer-'+'3'*64+'.json --id '+'3'*64,
                behavior_anchor='fn-'+'7'*20)


class AnswerPage(TestCase):
    def test_exact_evidence_links_and_no_scripts(self):
        record=example()
        raw=render(record)
        self.assertEqual(raw,render(decode(encode(record))))
        page=raw.decode()
        parsed=_Links(page)
        self.assertNotIn('script',parsed.tags)
        self.assertIn("default-src 'none'",page)
        self.assertIn('width=device-width',page)
        self.assertTrue(all(link[1:] in parsed.ids for link in parsed.links if link.startswith('#')))
        self.assertEqual(len(set(parsed.ids)),len(parsed.ids))
        for url in ('index.html','answer-'+record['id']+'.json',record['source']['url'],
                    'https://github.com/other/demo/tree/'+'b'*40,
                    'https://github.com/publisher/guide/tree/'+'a'*40,
                    'https://github.com/publisher/guide/actions/runs/42/attempts/2'):
            self.assertIn(url,parsed.links)
        for case in record['cases']:
            anchor=record['behavior_anchor']+'-'+sha(encode(case['id']))[:16]
            self.assertIn('behavior.html#'+anchor,parsed.links)
            self.assertIn(escape(case['input']),page)
            self.assertIn(escape(case['expected']),page)
        for key in ('question','answer','limit','id','replay','plan_sha256','image'):
            self.assertIn(escape(record[key]),page)
        for key in ('blob','sha256','span_sha256'):
            self.assertIn(record['source'][key],page)
        for text in ('Control','--expected HASH','Python 3.12','Docker','Git','x86-64','../demo',
                     record['generator']['sha256'],'v3','enabled'):
            self.assertIn(text,page)

    def test_local_run_has_no_hosted_generator_claim(self):
        record=example()
        record.update(origin=None,generator=dict(sha256='4'*64,repo=None,revision=None))
        page=render(record).decode()
        self.assertIn('Local run',page)
        self.assertNotIn('/actions/runs/',page)
        self.assertNotIn('--publication',page)
        self.assertNotIn('publisher/guide',page)
        self.assertIn('4'*64,page)

    def test_nonpassing_pair_keeps_replay_separate(self):
        for outcome,status,label in [('fail','failed','Failed'),('error','error','Run error')]:
            record=example()
            record['cases'][1]['outcome']=outcome
            record['status']=status
            record['verification']['expectation']=status
            record['answer']='Insufficient evidence.'
            page=render(record).decode()
            self.assertIn(label,page)
            self.assertIn('Insufficient evidence.',page)
            self.assertIn('A replay can match even when a case fails',page)
            record['status']='supported'
            with self.assertRaises(ValueError):
                render(record)

    def test_untrusted_text_is_inert(self):
        record=example()
        hostile='</code><script>alert("hello")</script>&'
        record['project']['name']=hostile
        record['cases'][0]['input']=hostile
        record['limit']=hostile
        record['question']=hostile
        page=render(record).decode()
        self.assertNotIn(hostile,page)
        self.assertNotIn('script',_Links(page).tags)
        self.assertGreaterEqual(page.count(escape(hostile)),4)

    def test_reject_injected_or_retargeted_links(self):
        record=example()
        for key,field,value in [('source','url','javascript:alert(1)'),
                                ('source','path','../other.py'),
                                ('source','line',10),
                                ('project','repo','wrong/repo'),
                                ('generator','repo','../unsafe'),
                                ('generator','revision','f'*40),
                                ('origin','run',True),
                                ('origin','attempt','1#invalid'),
                                ('','id','../other'),
                                ('','behavior_anchor','fn-0" onclick="bad')]:
            wrong=deepcopy(record)
            (wrong[key] if key else wrong)[field]=value
            with self.subTest(key=key,field=field),self.assertRaises(ValueError):
                render(wrong)
