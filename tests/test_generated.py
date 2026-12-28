"""Cross-check release and branch results without reading from the network."""
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from portal import architecture, generated, probe_runner
from portal.core import decode,load,encode,sha


def scan(source, key='sshpilot'):
    path='src/sshpilot/example.py' if key=='sshpilot' else 'src/flick-plugins.c'
    with patch('portal.architecture.source_files',return_value=[(path,'a'*40,source,'')]):
        return architecture.scan_revision(Path('.'),'1'*40,key)


def view(src,branch=None):
    data,obs=load()
    inputs={}
    plans={}
    for key,project in data['projects'].items():
        plans[key]=dict(commit=project['commit'],notes={},flows=[])
        inputs[key]=dict(release=dict(deepcopy(src),commit=project['commit']),
                         branch=dict(deepcopy(branch or src),commit=obs[key]['main_sha']))
        if key=='flickterm':
            for label in ['release','branch']:
                inputs[key][label]=dict(scan(b'void test(void) { kill(pid, 0); }',key),
                                         commit=inputs[key][label]['commit'])
    files={}
    report=architecture.summarize(data,obs,inputs,plans)
    generated.add(files,report,None)
    return report,decode(files['architecture/evidence.json']),inputs


class EvidenceGeneration(TestCase):
    def test_recheck_exact_position_and_commit(self):
        fixture=scan(b'import subprocess\nsubprocess.run(["DO-NOT-PRINT"], shell=False)\n')
        report,export,inputs=view(fixture)
        self.assertEqual(architecture.extract(report),inputs)
        self.assertNotIn(b'DO-NOT-PRINT',encode(export))
        for key,project in export['projects'].items():
            obj,=project['release']['records']
            self.assertEqual(obj['state'],'source_match')
            self.assertTrue(obj['observation']['limit'])
            self.assertTrue(obj['source'].endswith(f"#L{obj['line']}-L{obj['end']}"))
            self.assertNotEqual(obj['id'],project['branch']['records'][0]['id'])
            self.assertEqual(project['release']['queue'],[obj['id']])
            self.assertFalse(report['projects'][key]['release']['counts']['documented'])
            self.assertFalse(report['projects'][key]['cases'])
            with patch('portal.architecture.scan_revision',return_value=inputs[key]['release']):
                got=generated.reproduce(key,Path('.'),obj['commit'],obj['id'])
                self.assertEqual(got['state'],'match')
                with self.assertRaisesRegex(ValueError,'did not reproduce'):
                    generated.reproduce(key,Path('.'),'d'*40,obj['id'])

    def test_unknown_and_changed_are_not_given_release_credit(self):
        fixture=scan(b'import subprocess\nsubprocess.run(args, shell=False)\n')
        changed=scan(b'import subprocess\nsubprocess.run(args, **runtime)\n')
        changed['files'][0]['blob']='c'*40
        report,export,inputs=view(fixture,changed)
        app=export['projects']['sshpilot']
        self.assertEqual(app['release']['counts']['process']['checked'],1)
        self.assertEqual(app['branch']['counts']['process']['pending'],1)
        obj,=app['branch']['records']
        self.assertIsNone(obj['observation'])
        self.assertEqual(obj['state'],'unresolved')
        self.assertEqual(obj['comparison'],'changed')
        self.assertEqual(architecture.extract(report),inputs)
        self.assertNotIn('fact',changed['files'][0]['calls'][0])

    def test_incompatible_fact_or_missing_span_fails(self):
        src=scan(b'import subprocess\nsubprocess.run(cmd,shell=False)\n')
        call=src['files'][0]['calls'][0]
        for field,value in [('span','a'),('fact','py.network.stream'),('fact','c.process.probe')]:
            with self.subTest(field=field),patch.dict(call,{field:value}),self.assertRaises(ValueError):
                view(src)

    def test_case_details_are_release_only_and_failures_are_visible(self):
        inputs=probe_runner.PINS['sshpilot']
        source=next(iter(inputs[1]))
        obj={'release':dict(commit=inputs[0],files=[dict(path=source,url='https://github.com/mfat/sshpilot')])}
        report=dict(projects=dict(sshpilot=dict(commit=inputs[0],results={'credential-display':'fail',
                    'headless-secret-policy':'error'})),checked='2026-12-28T12:00:00+00:00',
                    origin=dict(repo=probe_runner.REPO,revision='c'*40,run=10,attempt=1))
        cases=generated._tests('sshpilot',obj,report)
        self.assertEqual([c['outcome'] for c in cases],['fail','error'])
        self.assertTrue(cases[0]['source'][0]['url'].endswith('#L172-L179'))
        obj['release']['commit']='0'*40
        with self.assertRaises(ValueError):generated._tests('sshpilot',obj,report)
