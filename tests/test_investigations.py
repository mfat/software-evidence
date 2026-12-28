"""Positive and negative tests using original pre-investigation source identities."""
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from portal import archive, generated, investigation_page as page, investigations as pilot
from portal.core import decode, encode, load, read, sha


def fixture():
    # Original identities from the release queues, without application code.
    rows = read(Path(__file__).with_name('investigation_records.json'))
    data,_ = load()
    report = dict(scanner='0'*64,projects={})
    for key,p in data['projects'].items():
        files = []
        for ident,r in rows.items():
            if r['project'] != key:
                continue
            if sha(encode(r)) != ident:
                raise ValueError('Fixture record identity changed')
            call = dict(category=r['topic'],function=r['function'],line=r['line'],end=r['end'],
                        symbol=r['symbol'],column=r['column'],span=r['span_sha256'],note=None)
            f = next((f for f in files if f['path'] == r['path']),None)
            if not f:
                f = dict(path=r['path'],blob=r['blob'],url='https://example.invalid/',
                         area='test',change='same',calls=[])
                files.append(f)
            f['calls'].append(call)
        view = dict(commit=p['commit'],files=files,counts={'skipped':0})
        # Deliberately use the same commit on the branch to check release-only binding.
        report['projects'][key] = dict(**p,observed='',scope='',release=view,branch=deepcopy(view))
    return report


class Investigations(TestCase):
    def setUp(self):
        self.plan = pilot.plan()
        self.origin = dict(repo='mfat/software-evidence',revision='a'*40,job='probes',run=10,attempt=3)
        self.names = [c['id'] for s in self.plan['suites'].values() for c in s['cases']]
        self.receipt = dict(schema=pilot.SCHEMA,origin=self.origin,checked='2026-12-28T00:00:00+00:00',
                            platform='ubuntu-24.04',python='3.12.3',plan_sha256=sha(encode(self.plan)),
                            results=dict.fromkeys(self.names,'pass'))

    def test_release_links_and_queue(self):
        report,files = fixture(),{}
        ref = page.add(files,report,self.receipt,self.origin)
        self.assertEqual(sha(files[ref['path']]),ref['sha256'])
        out = decode(files[ref['path']])
        self.assertEqual(sha(encode(out['plan'])),out['execution']['plan_sha256'])
        html = files[ref['page']].decode()
        self.assertIn('runs/10/attempts/3',html)
        generated.add(files,report,None)
        app_records = decode(files['architecture/evidence.json'])['projects']
        for key,app in out['projects'].items():
            self.assertEqual(len(app['cases']),28)
            for name in {c['suite'] for c in app['cases']}:
                self.assertIn(f'href="#group-{name}"',html)
                self.assertEqual(html.count(f'id="group-{name}"'),1)
            self.assertEqual(app_records[key]['release']['queue'],[])
            self.assertEqual(len(app_records[key]['branch']['queue']),28)
            self.assertTrue(all('investigation' not in r for r in app_records[key]['branch']['records']))
            for case in app['cases']:
                self.assertIn('id="'+case['id']+'"',html)
                self.assertIn(case['inventory'],html)
                self.assertIn(case['open'],html)
                self.assertTrue(all(app['commit'] in r['url'] for r in case['references']))
                self.assertTrue(all(self.origin['revision'] in link for link in case['drivers']))

    def test_archive_uses_original_plan_and_outcomes(self):
        report=page.bind(fixture(),self.plan,self.receipt)
        index=archive._investigation_summary(report)
        self.assertEqual(len(index['projects']['sshpilot']['results']),28)
        self.assertEqual(len(index['projects']['flickterm']['results']),28)
        with patch.dict(report['projects']['sshpilot']['cases'][0],outcome='fail'), self.assertRaises(ValueError):
            archive._investigation_summary(report)
        self.plan['runner_sha256']='b'*64
        with self.assertRaises(ValueError):
            archive._investigation_summary(report)

    def test_omitted_suite_or_unrendered_group_rejected(self):
        with patch.dict(page.GROUPS,{},clear=True), self.assertRaises(ValueError):
            page.bind(fixture(),self.plan,self.receipt)
        self.plan['suites'].pop('ssh_requests')
        with self.assertRaises(ValueError):
            page.bind(fixture(),self.plan,self.receipt)

    def test_every_suite_rejects_changed_files_before_execution(self):
        for name,spec in self.plan['suites'].items():
            with self.subTest(name=name), patch('portal.investigations.subprocess.run') as run:
                with self.assertRaises(ValueError):
                    pilot.exercise(name,spec,{p:('a'*40,b'changed') for p in spec['inputs']})
                run.assert_not_called()

    def test_failures_return_to_queue(self):
        report,files = fixture(),{}
        self.receipt['results'][self.names[0]]='fail'
        self.receipt['results'][self.names[-1]]='error'
        ref = page.add(files,report,self.receipt,self.origin)
        generated.add(files,report,None)
        html=files[ref['page']]
        self.assertEqual(html.count(b'Expected behavior'),2)
        for label in (b'Failed',b'Run error'):
            self.assertIn(label,html)
        for app in decode(files['architecture/evidence.json'])['projects'].values():
            release=app['release']
            pending,=release['queue']
            self.assertNotEqual(next(x['investigation']['outcome'] for x in release['records']
                                     if x['id']==pending),'pass')

    def test_incomplete_or_wrong_attempt_rejected(self):
        for changes in (dict(origin=dict(self.origin,attempt=4)),dict(plan_sha256='f'*64),
                        dict(results={}),dict(results=dict.fromkeys(self.names,'ok'))):
            with self.assertRaises(ValueError):
                pilot.validate(dict(self.receipt,**changes),self.origin)

    def test_changed_blob_and_misplaced_citation_rejected(self):
        report=fixture()
        f=report['projects']['sshpilot']['release']['files'][0]
        with patch.dict(f,blob='d'*40), self.assertRaises(ValueError):
            page.bind(report,self.plan,self.receipt)
        for r in self.plan['suites']['ssh_credentials']['cases'][0]['references']:
            r['lines']=[1,1]
        with self.assertRaises(ValueError):
            page.bind(report,self.plan,self.receipt)

    def test_unsafe_input_paths_and_duplicate_ids_rejected(self):
        spec=self.plan['suites']['ssh_credentials']
        for p in ('src/../../another.py','/src/another.py','src/link.c'):
            with patch.dict(spec['inputs'],{p:'d'*64}), self.assertRaises(ValueError):
                pilot.check_suite('ssh_credentials',spec)
        spec['cases'][1]['id']=spec['cases'][0]['id']
        spec.pop('drivers')
        with patch('portal.investigations.read',return_value=spec), self.assertRaisesRegex(ValueError,'Repeated'):
            pilot.plan()

    def test_only_complete_expected_results_accepted(self):
        names=['a','b']
        self.assertEqual(pilot.parse(names,1,'a pass\nb fail\n'),{'a':'pass','b':'fail'})
        for code,raw in ((1,'a pass\nb pass\n'),(0,'a pass\n'),(2,''),(0,'a pass\nb fail\n'),
                         (0,'b pass\na pass\n'),(0,'a pass\nb pass\nextra\n')):
            self.assertEqual(pilot.parse(names,code,raw),dict.fromkeys(names,'error'))
