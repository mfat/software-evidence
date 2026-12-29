"""1C exercises the real public verifier with an unrelated release and independent clone."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import __main__, behavior, core
from tests import test_project_answer


class MissingCase(TestCase):
    def test_incomplete_record_has_its_own_diagnostic_and_receipt(self):
        sample=test_project_answer.AnswerSelection()
        sample.setUp()
        answer=sample.record('PPPP')
        with TemporaryDirectory() as tmp,patch.object(behavior,'execute',side_effect=AssertionError):
            root=Path(tmp)
            for folder,data in [('registry',sample.p),('plans',sample.plan)]:
                (root/folder).mkdir()
                (root/folder/'sample.json').write_bytes(core.encode(data))
            report=root/'answer.json'
            args=['projects','verify-answer','--git',str(root),'--report',str(report),'--id',answer['id'],
                  '--registry',str(root/'registry'),'--plans',str(root/'plans'),'--project','sample']
            for field in ('cases','function_outcomes','unshown_case','outcome'):
                doc=core.decode(core.encode(answer))
                if field=='cases':
                    doc['cases'].pop()
                elif field=='outcome':
                    del doc['cases'][0]['outcome']
                else:
                    del doc['function_outcomes']['pair-1' if field=='unshown_case' else 'pair-2-control']
                report.write_bytes(core.encode(doc))
                html=root/(field+'.html')
                with self.subTest(field=field):
                    code,result=invoke(args+['--html',str(html)])
                    self.assertEqual(code,1)
                    self.assertEqual(result['reason'],'missing_case')
                    self.assertEqual(result['verification']['expectation'],'unavailable')
                    self.assertIn('Missing case',html.read_text())
                    self.assertNotIn(str(root),html.read_text())


    def test_substituted_file_and_missing_worker_results_never_receive_replay_credit(self):
        sample=test_project_answer.AnswerSelection()
        sample.setUp()
        answer=sample.record('PPPP')
        target=sample.plan['targets'][0]
        raw=b'from urllib.parse import urlsplit\ndef split(value):\n    return urlsplit(value).path\n'
        self.assertEqual(core.sha(raw),target['sha256'])
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for folder,data in [('registry',sample.p),('plans',sample.plan)]:
                (root/folder).mkdir()
                (root/folder/'sample.json').write_bytes(core.encode(data))
            report=root/'answer.json'
            report.write_bytes(core.encode(answer))
            args=['projects','verify-answer','--git',root,'--report',report,'--id',answer['id'],
                  '--registry',root/'registry','--plans',root/'plans','--project','sample']
            for changed in (True,False):
                html=root/('file.html' if changed else 'worker.html')
                file=('path.py',target['blob'],raw+b'# changed outside the span\n' if changed else raw,None)
                with patch.object(behavior,'release_files',return_value=[file]),\
                        patch.object(behavior.sandbox,'build',return_value='test'),\
                        patch.object(behavior.sandbox,'run',return_value={'pair-1':'pass'}) as run:
                    code,result=invoke(args+['--html',html])
                self.assertEqual(code,1)
                self.assertEqual(run.call_count,int(not changed))
                self.assertEqual(result['reason'],'source_unavailable' if changed else 'replay_unavailable')
                self.assertEqual(result['verification']['source_replay'],'unavailable' if changed else 'match')
                self.assertNotIn('Replay matched',html.read_text())
                self.assertIn('Unavailable',html.read_text())

    def test_refuses_to_replace_an_existing_receipt(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            html=root/'original.html'
            html.write_bytes(b'keep')
            code,result=invoke(['projects','verify-answer','--git',root,'--report',root/'missing.json',
                                '--project','sample','--registry',root,'--id','a'*64,'--html',html])
            self.assertEqual(code,1)
            self.assertIn('receipt_error',result)
            self.assertEqual(html.read_bytes(),b'keep')


def invoke(args):
    with patch.object(sys,'argv',['portal',*map(str,args)]),redirect_stdout(StringIO()) as out:
        code=__main__.main()
    return code,json.loads(out.getvalue())


class TrialSuite(TestCase):
    def test_one_change_at_a_time_from_an_independent_clone(self):
        from tools import verification_trials as suite
        from portal import trials
        def run(image,target,source,reverse):
            self.assertEqual(source,suite.SOURCE)
            fn=behavior.extract.select(source,target['function'],target['contract']).load()
            pairs=target['pairs']
            vectors=behavior.agent.vectors
            return {c['id']:vectors.run(pairs,fn,c['id']) for c in vectors.cases(pairs)}
        with patch.object(behavior.sandbox,'build',return_value='fixture'),\
                patch.object(behavior.sandbox,'run',side_effect=run) as runner,\
                patch.object(suite,'invoke',side_effect=invoke):
            report=suite.exercise()
        trials.validate(report)
        self.assertEqual(runner.call_count,7)  # three originals, three replays and a redated replay
        rows={row['scenario']:row for row in report['trials']}
        self.assertEqual(len(rows),13)
        for k in ('file','tag','control','project','platform','generator'):
            with self.subTest(change=k):
                self.assertEqual(rows[k]['exit_code'],1)
                self.assertEqual(rows[k]['reason'],k+'_mismatch')
                self.assertEqual(rows[k]['verification']['independent_digest'],'not_supplied')
                self.assertEqual(rows[k]['verification']['behavioral_replay'],'not_run')
        self.assertEqual(rows['moved_tag']['verification']['source_replay'],'unavailable')
        self.assertEqual(rows['missing']['reason'],'missing_case')
        self.assertEqual(rows['redated']['sha256'],rows['retained']['sha256'])
        self.assertNotEqual(rows['good']['sha256'],rows['retained']['sha256'])
        self.assertEqual(rows['redated']['verification']['behavioral_replay'],'match')
        self.assertEqual(rows['retained']['verification']['independent_digest'],'mismatch')
        for key,status in [('good','supported'),('failed','failed'),('error','error')]:
            self.assertEqual(rows[key]['verification'],dict(internal_consistency='match',
                independent_digest='match',source_replay='match',behavioral_replay='match',expectation=status))


class TrialPublication(TestCase):
    def setUp(self):
        from portal import trials, project_identity as identity
        self.trials=trials
        self.where=dict(repo='example/guide',revision='a'*40,run=123,attempt=1)
        rows=[]
        for scenario in trials.ORDER:
            code,reason,checks=trials.expected(scenario)
            key={'moved_tag':'good','retained':'redated'}.get(scenario,scenario)
            rows.append(dict(scenario=scenario,sha256=core.sha(key.encode()),exit_code=code,
                             verification=checks,reason=reason))
        self.report=dict(schema=trials.SCHEMA,origin=self.where,observed_at='2026-12-29T01:02:03+00:00',
                         generator_sha256=identity.generator_digest(),fixture_commit=trials.FIXTURE,
                         platform=behavior.sandbox.PLATFORM,image=behavior.sandbox.IMAGE,trials=rows)

    def test_job_agreement_ignores_only_the_wall_clock(self):
        import os
        t=self.trials
        other=dict(self.report,observed_at='2026-12-29T02:03:04+00:00')
        env=dict(VERIFICATION_TRIALS=core.encode(self.report).decode().removesuffix('\n'),
                 VERIFICATION_REPLAY=t.comparison(other))
        with patch.dict(os.environ,env,clear=True),patch.object(t.identity,'origin',return_value=self.where):
            self.assertEqual(t.hosted(),self.report)
            for changed in [dict(other,origin=dict(self.where,attempt=2)),
                            dict(other,origin=dict(self.where,revision='e'*40))]:
                with patch.dict(os.environ,VERIFICATION_REPLAY=t.comparison(changed)),self.assertRaises(ValueError):
                    t.hosted()
            wrong=core.decode(core.encode(other))
            wrong['trials'][1]['sha256']='f'*64
            with patch.dict(os.environ,VERIFICATION_REPLAY=t.comparison(wrong)),self.assertRaises(ValueError):
                t.hosted()
            del os.environ['VERIFICATION_REPLAY']
            with self.assertRaises((KeyError,ValueError)):
                t.hosted()

    def test_reject_unexpected_result_or_extra_fields(self):
        for key,value in [('fixture_commit','c'*40),('generator_sha256','d'*64),('platform','bogus'),
                          ('trials',self.report['trials'][:-1]),('log','private')]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.trials.validate(dict(self.report,**{key:value}))
        for field,value in [('reason','match'),('sha256','bad'),('exit_code',True),('verification',{}),
                            ('scenario','good'),('note','secret')]:
            changed=core.decode(core.encode(self.report))
            changed['trials'][1][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.trials.validate(changed)

    def test_combined_site_rebuilds_trials_and_rejects_cross_run_results(self):
        from portal import projects, project_scan
        pin=dict(id='sample',name='Sample',repo='example/sample',tag='v3',commit='b'*40,roots=['.'])
        snapshot=dict(commit=pin['commit'],branch='main',latest_tag=None,latest_commit=None,
                      checked_at=self.report['observed_at'])
        scan=project_scan.scan(pin['id'],pin['commit'],[])
        reports={'sample':projects.assemble(pin,snapshot,scan,scan,origin=self.where)}
        with TemporaryDirectory() as tmp:
            site=Path(tmp)/'full'
            digest=core.build(site,*core.load(),repositories=reports,verification_trials=self.report)
            self.assertEqual(core.verify(site,digest)['verification_trials'],13)
            catalog=core.read(site/'catalog.json')['verification_trials']
            self.assertEqual(catalog['sha256'],core.sha((site/catalog['path']).read_bytes()))
            self.assertIn('verification/index.html',(site/'index.html').read_text())
            self.assertIn('../verification/index.html',(site/'projects/index.html').read_text())
            self.assertEqual(core.read(site/catalog['path']),self.report)
            with self.assertRaises(ValueError):
                core.build(site,*core.load(),repositories=reports,
                           verification_trials=dict(self.report,origin=dict(self.where,run=124)))
            with self.assertRaises(ValueError):
                core.build(site,*core.load(),verification_trials=self.report)

    def test_publication_needs_both_read_only_workers_and_both_public_files(self):
        workflow=(core.BASE/'.github/workflows/pages.yml').read_text()
        first,second=workflow.split('\n  behavior:\n')[1].split('\n  behavior-replay:\n')
        second,build=second.split('\n  build:\n')
        for job in (first,second):
            self.assertIn('run: python3 -B -m tools.verification_trials --actions',job)
            self.assertIn('contents: read',job)
            self.assertNotIn('write',job)
        self.assertIn('VERIFICATION_TRIALS: ${{ needs.behavior.outputs.trials }}',build)
        self.assertIn('VERIFICATION_REPLAY: ${{ needs.behavior-replay.outputs.trials }}',build)
        self.assertIn('verification/index.html verification/report.json',build)
