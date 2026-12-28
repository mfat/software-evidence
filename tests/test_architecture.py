"""Coverage belongs to one exact match, only in the annotated release."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from portal import architecture as a
from portal.core import DATA, load, read, encode, decode, sha

class ArchitectureTests(unittest.TestCase):
    def setUp(self):
        self.data,self.snap=load()
        self.plans=read(DATA/'architecture.json')
        self.raw={}
        # Fixture contains one call for each mapped location and no application code.
        for key, plan in self.plans.items():
            files={}
            rule='py.file.read' if key=='sshpilot' else 'c.file.read'
            for n in plan['notes'].values():
                entry=files.setdefault(n['path'],{'path':n['path'],'blob':n['blob'],'calls':[]})
                entry['calls'].append(dict(line=n['line'],column=n['column'],end=n['line'],
                    category='file-read',rule=rule,symbol=n['symbol'],function='test'))
            self.raw[key]={'release':{'commit':plan['commit'],'files':list(files.values())},
                'branch':{'commit':self.snap[key]['main_sha'],'files':deepcopy(list(files.values()))}}

    def report(self):
        return a.summarize(self.data,self.snap,self.raw,self.plans)

    def test_totals_derived_and_exact(self):
        first=self.raw['sshpilot']['release']['files'][0]
        extra=dict(first['calls'][0],column=850)
        first['calls'].append(extra)
        self.raw['sshpilot']['branch']['files'][0]['blob']='b'*40
        obj=self.report()['projects']['sshpilot']
        counts=obj['release']['counts']
        self.assertEqual(counts['undocumented'],1)
        self.assertEqual(counts['documented']+1,counts['total'])
        self.assertEqual(counts['review'],len(first['calls']))
        self.assertFalse(obj['release']['files'][0]['calls'][-1]['note'])
        self.assertFalse(any(c['note'] for f in obj['branch']['files'] for c in f['calls']))
        self.assertEqual(a.extract(self.report()),self.raw)

    def test_changed_pin_or_anchor_fails(self):
        with patch.dict(self.raw['flickterm']['branch'],commit='a'*40):
            with self.assertRaisesRegex(ValueError,'Stale'):self.report()
        with patch.dict(self.raw['sshpilot']['release']['files'][0],blob='a'*40):
            with self.assertRaisesRegex(ValueError,'annotations'):self.report()

    def test_no_credit_from_unrelated_question(self):
        note=next(n for n in self.plans['sshpilot']['notes'].values() if n.get('test_scope'))
        with patch.dict(note,question='command-notifications'):
            with self.assertRaisesRegex(ValueError,'outside'):self.report()

    def test_html_payload_is_inert(self):
        self.raw['sshpilot']['release']['files'][0]['calls'][0]['function']='</script><script>alert(0)</script>'
        files={}
        catalog=a.add_explorer(files,self.data,self.snap,self.raw)
        self.assertNotIn(b'<script>alert',files['architecture/index.html'])
        self.assertEqual(catalog['sha256'],sha(files[catalog['inventory']]))
        self.assertEqual(a.extract(decode(files[catalog['inventory']])),self.raw)

    def test_source_check_status_explains_coverage(self):
        files={}
        a.add_explorer(files,self.data,self.snap,self.raw)
        html=files['architecture/index.html'].decode()
        self.assertIn('<th>Awaiting explanation</th>',html)
        self.assertIn("pending:'Awaiting explanation'",html)
        self.assertIn('does not indicate a security problem',html)
        self.assertNotIn('unresolved calls',html)

    def test_unreadable_files_never_count_as_processed(self):
        fixtures=[('src/sshpilot/bad.py','a'*40,b'if :',''),
                  ('src/sshpilot/raw.py','b'*40,b'\xff',''),
                  ('src/sshpilot/empty.py','c'*40,b'',''),
                  ('src/sshpilot/legacy.py','e'*40,b'import socket\rsocket.socket()\r',''),
                  ('run.py','d'*40,None,'Not a regular file')]
        with patch('portal.architecture.source_files',return_value=fixtures):
            s=a.scan_revision(Path('.'),'1'*40,'sshpilot')
        self.assertEqual(sum('skip' in f for f in s['files']),4)
        with patch('portal.architecture.source_files',return_value=fixtures[:2]):
            with self.assertRaises(ValueError):a.scan_revision(Path('.'),'1'*40,'sshpilot')

    def test_component_map_includes_empty_files_without_granting_credit(self):
        files=self.raw['sshpilot']['release']['files']
        files.extend([dict(path='src/sshpilot/spare.py',blob='d'*40,calls=[]),
                      dict(path='src/sshpilot/missing.py',blob='c'*40,calls=[],skip='Cannot read')])
        report=self.report()
        project=report['projects']['sshpilot']
        for label in ('release','branch'):
            view=project[label]
            for name,count in view['counts'].items():
                self.assertEqual(count,sum(g[name] for g in view['components'].values()))
        group=project['release']['components']['Other files']
        self.assertTrue(group['question'])
        self.assertGreaterEqual(group['files'],1)
        self.assertEqual(group['skipped'],1)
        self.assertTrue(all('documented' not in g for g in project['branch']['components'].values()))
        for areas in a.AREAS.values():
            self.assertTrue(all(name in a.GUIDE for name,_ in areas))
