"""Check portable test pages, pinned links, outcome counts and hostile strings."""
from copy import deepcopy
from html import escape
from html.parser import HTMLParser
from unittest import TestCase

from portal.behavior_page import render
from portal.project_identity import metadata
from portal.core import decode, encode


class _Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.links, self.tags = [], [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for k,v in attrs:
            if k=='id':
                self.ids.append(v)
            if k=='href':
                self.links.append(v)


class BehaviorPage(TestCase):
    def setUp(self):
        cases = [dict(id='ordinary',input='Synthetic label',expected='Text is preserved.',
                      outcome='pass',control=True),
                 dict(id='private',input='Synthetic secret',expected='The marker disappears.',
                      outcome='fail',control=False)]
        result = dict(path='lib/worker #1&2.py',blob='c'*40,sha256='1'*64,function='clean',
                      line=12,end=15,span_sha256='2'*64,contract='redact-text',dependencies=['re'],
                      title='Hide private values',method='Check the returned text.',
                      limit='Other logging paths remain untested.',cases=cases)
        second = deepcopy(result)
        second['path']='other/worker.py'
        second['cases'][0]['outcome']='error'
        second['cases'][1]['outcome']='pass'
        origin = dict(repo='publisher/evidence',revision='b'*40,run=98,attempt=2)
        image = 'python:slim@sha256:'+'4'*64
        fields = metadata(origin,'2026-12-29T11:53:29+00:00',image=image,expectation='error')
        self.report = dict(schema='software-evidence/behavior/2',
                           project=dict(id='example',name='Example',repo='example/client',
                                        roots=['.'],tag='v1',commit='a'*40),
                           **fields,plan_schema='software-evidence/behavior-plan/1',
                           results=[result,second],programs={'portal/behavior.py':'3'*64},
                           image=image,plan_sha256='5'*64,
                           counts={'functions':2,'cases':4,'pass':2,'fail':1,'error':1,'controls':2})

    def page(self):
        raw=render(self.report)
        self.assertEqual(render(decode(encode(self.report))),raw)
        html=raw.decode()
        parsed=_Links(html)
        self.assertEqual(len(parsed.ids),len(set(parsed.ids)))
        self.assertTrue(all(link[1:] in parsed.ids for link in parsed.links if link.startswith('#')))
        return html,parsed

    def test_hosted_report_links_case_details_and_bindings(self):
        html,parsed=self.page()
        for url in ('index.html','behavior.json',
                    'https://github.com/publisher/evidence/actions/runs/98/attempts/2',
                    'https://github.com/publisher/evidence/tree/'+'b'*40,
                    'https://github.com/publisher/evidence/blob/'+'b'*40+'/portal/behavior.py',
                    'https://github.com/example/client/tree/'+'a'*40,
                    'https://github.com/example/client/blob/'+'a'*40+'/lib/worker%20%231%262.py#L12-L15'):
            self.assertIn(url,parsed.links)
        for digit in '12345':
            self.assertIn(digit*64,html)
        self.assertIn('Two jobs ran the cases in opposite orders.',html)
        self.assertIn('python3 -m portal behavior verify --project example --git ../example --report behavior.json',html)
        self.assertIn('The marker disappears.',html)
        self.assertIn('Other logging paths remain untested.',html)
        self.assertIn('2 control cases',html)
        self.assertEqual(html.count('>Control</span>'),2)
        self.assertEqual(html.count('>Passed</span>'),2)
        self.assertEqual(html.count('>Failed</span>'),1)
        self.assertEqual(html.count('>Run error</span>'),1)
        self.assertEqual(html.count('A control did not pass.'),1)

    def test_local_single_function_no_hosted_claims(self):
        fields = metadata(None,self.report['observed_at'],image=self.report['image'],expectation='failed')
        self.report.update(**fields,results=self.report['results'][:1],
                           counts={'functions':1,'cases':2,'pass':1,'fail':1,'error':0,'controls':1})
        html,parsed=self.page()
        self.assertIn('Local run',html)
        self.assertIn('one control case',html)
        self.assertIn('one selected Python function',html)
        self.assertNotIn('Two jobs',html)
        self.assertFalse(any('/actions/runs' in u for u in parsed.links))
        self.assertNotIn('A control did not pass.',html)

    def test_no_execution_or_private_output(self):
        bad='</td><script src="bad"></script>'
        self.report['project']['name']=bad
        self.report['results'][0].update(title=bad,dependencies=[bad],log='PRIVATE')
        self.report['results'][0]['cases'][1].update(input=bad,expected=bad,stdout='PRIVATE')
        html,parsed=self.page()
        self.assertIn(escape(bad),html)
        self.assertNotIn('PRIVATE',html)
        self.assertNotIn('script',parsed.tags)
        self.assertIn("default-src 'none'",html)

    def test_bad_bindings_and_counts_rejected(self):
        for path,edits in [
                (['project'],[dict(id='unsafe --command'),dict(repo='../..'),dict(commit='main')]),
                (['origin'],[dict(repo='evil/..'),dict(attempt=True),dict(run=-1),dict(revision='branch')]),
                (['results',0],[dict(line=0),dict(end=1),dict(path='../source.py'),dict(blob='oops'),
                                dict(sha256='abc'),dict(span_sha256='abc'),dict(cases=[])]),
                (['counts'],[dict(cases=8),dict(error=True),dict(controls=1)]),
                ([],[dict(schema='other'),dict(plan_sha256='bad'),dict(programs={'../unsafe':'0'*64})])]:
            for edit in edits:
                report=deepcopy(self.report)
                dest=report
                for part in path:
                    dest=dest[part]
                dest.update(edit)
                with self.subTest(edit=edit),self.assertRaises(ValueError):
                    render(report)
