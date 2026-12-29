"""Gate 1A. Start from the published record and a separate release clone."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, core, project_site
from tests import test_behavior_cli as helpers
from tests.test_behavior_agent_flow import SOURCE, PAIRS, fixture_run


class PortableAnswer(TestCase):
    invoke=helpers.GeneratedBehaviorCLI.invoke

    def test_clean_clone_replays_record_instead_of_accepting_saved_result(self):
        with ExitStack() as stack:
            root=Path(stack.enter_context(TemporaryDirectory()))
            repo,clone,registry,plans,results,site=(root/k for k in ('app','clone','registry','plans','results','site'))
            for d in (repo,plans,results):
                d.mkdir()
            def git(*args):
                subprocess.run(['git','-c','user.name=Fixture','-c','user.email=test@example.invalid',
                                *args],check=True,cwd=repo)
            git('init','-q','--template=','--object-format=sha1','-b','main')
            (repo/'options.py').write_bytes(SOURCE)
            git('add','options.py')
            git('commit','-qm','release')
            git('tag','v1')
            (repo/'options.py').write_text('raise RuntimeError("wrong revision")')
            git('commit','-qam','development')
            git('clone','--no-local','--bare','-q','--branch','v1',str(repo),str(clone))
            self.invoke('projects','add','sample/Demo','--git',repo,'--tag','v1','--registry',registry)
            p=core.read(registry/'demo.json')
            files=list(behavior.release_files(p,repo))
            target=behavior.chosen(p,files,'options.py:enabled')
            packet=behavior.agent.request(p,target)
            reply=dict(request_sha256=core.sha(core.encode(packet)),pairs=PAIRS[:1])
            draft=behavior.agent.draft(p,target,packet,reply)
            plan=behavior.discover(p,files,drafts=[draft])
            (plans/'demo.json').write_bytes(core.encode(plan))
            docker=os.getenv('PORTAL_DOCKER_TEST')=='1'
            if not docker:
                stack.enter_context(patch.object(behavior.sandbox,'build',return_value='test'))
                stack.enter_context(patch.object(behavior.sandbox,'run',side_effect=fixture_run))
            args=['--project','demo','--registry',registry,'--plans',plans]
            measured=results/'demo.json'
            self.invoke('behavior','run',*args,'--git',repo,'--out',measured)
            self.invoke('projects','build','--registry',registry,'--plans',plans,
                        '--local-results',results,'--git','demo='+str(repo),'--out',site)
            folder=site/'demo'
            records=list(folder.glob('answer-*.json'))
            self.assertEqual(len(records),1,'Expected one independently replayable answer')
            record=core.read(records[0])
            ident=record['id']
            self.assertEqual(records[0].name,'answer-'+ident+'.json')
            self.assertIn(ident,(folder/('answer-'+ident+'.html')).read_text())
            self.assertIn(ident,(folder/'index.html').read_text())
            self.assertIn(ident,(folder/'behavior.html').read_text())
            self.assertEqual([c['control'] for c in record['cases']],[False,True])
            self.assertEqual(record['source']['function'],'enabled')
            self.assertEqual(record['project'],p)
            self.assertTrue(record['generator']['sha256'])
            self.assertIn('verify-answer',record['replay'])
            self.invoke('projects','check','--registry',registry,'--site',site)
            single=root/records[0].name
            single.write_bytes(records[0].read_bytes())
            measured.unlink()
            site.rename(root/'hidden-site')
            cmd=['projects','verify-answer',*args,'--id',ident,'--report',single,'--git',clone]
            with patch.object(behavior,'execute',wraps=behavior.execute) as executed:
                checked=json.loads(self.invoke(*cmd,'--expected',core.sha(single.read_bytes())))
                executed.assert_called_once()
            self.assertEqual(checked['id'],ident)
            self.assertEqual(checked['replay'],'match')
            self.assertEqual(checked['answer'],record['answer'])
            self.assertEqual(checked['status'],'supported')
            self.assertEqual(checked['verification'],dict(internal_consistency='match',
                             source_replay='match',behavioral_replay='match',independent_digest='match',
                             expectation='supported'))
            for key in ('origin','generator','observed_at','environment','plan_schema','plan_sha256','scanner'):
                self.assertEqual(checked[key],record[key])
                self.assertEqual(record[key],core.read(root/'hidden-site/demo/behavior.json')[key])
            if docker:
                print('Reproduced isolated answer in a fresh unrelated clone',ident,flush=True)
            with patch.object(behavior,'execute',side_effect=AssertionError('Bad record was executed')):
                self.invoke(*cmd,'--expected','0'*64,status=1)
                self.invoke(*cmd,'--id','f'*64,status=1)
                record['answer']='An unsupported claim'
                single.write_bytes(core.encode(record))
                self.invoke(*cmd,status=1)


class AnswerSelection(TestCase):
    """An answer must be chosen before outcomes are known."""
    def setUp(self):
        from portal import project_answer
        from tests.test_behavior_plan import entry
        self.answers=project_answer
        self.p=dict(id='sample',name='Sample',repo='test/sample',tag='v3',commit='b'*40,roots=['.'])
        files=[entry('path.py','''from urllib.parse import urlsplit
def split(value):
    return urlsplit(value).path
''')]
        target=behavior.chosen(self.p,files,'path.py:split')
        packet=behavior.agent.request(self.p,target)
        pairs=[dict(input='empty',expect='empty',control='http-root',control_expect='path-root'),
               dict(input='rtsp-feed',expect='path-feed',control='rtsp-live',control_expect='path-live')]
        reply=dict(request_sha256=core.sha(core.encode(packet)),pairs=pairs)
        draft=behavior.agent.draft(self.p,target,packet,reply)
        self.plan=behavior.discover(self.p,files,drafts=[draft])
        self.origin=dict(repo='publisher/evidence',revision='a'*40,run=101,attempt=1)

    def record(self,labels,origin=None):
        measured=behavior.report(self.plan,dict(plan_sha256=core.sha(core.encode(self.plan)),
                                                states=[labels]),origin)
        answer,=self.answers.records(measured)
        return answer

    def test_query_and_control_are_bound_without_selecting_by_success(self):
        good=self.record('PPPP',self.origin)
        self.assertEqual(good['source']['url'],'https://github.com/test/sample/blob/'+'b'*40+'/path.py#L2-L3')
        self.assertIn('query string',good['question'])
        self.assertIn('/feed/sample.m3u8',good['answer'])
        self.assertIn('caller',good['limit'])
        self.assertEqual(good['generator']['revision'],self.origin['revision'])
        self.assertEqual(good['id'],self.record('PPPP',dict(self.origin,run=345))['id'])
        for labels,status in [('PPEP','error'),('PPPF','failed'),('PPFP','failed'),('PPFE','error')]:
            answer=self.record(labels)
            self.assertEqual(answer['id'],good['id'])
            self.assertEqual(answer['status'],status)
            self.assertNotIn('it returned',answer['answer'])
            self.assertEqual([c['id'] for c in answer['cases']],['pair-2','pair-2-control'])

    def test_replay_requires_measured_agreement_even_outside_the_highlighted_pair(self):
        previous=self.record('PPPF')
        with TemporaryDirectory() as folder:
            f=Path(folder)/'record.json'
            f.write_bytes(core.encode(previous))
            args=f,previous['id'],self.p,self.plan,Path(folder)
            for codes in ('PPPF','PPPP','FPPF'):
                outcome=dict(plan_sha256=previous['plan_sha256'],states=[codes])
                with patch.object(behavior,'execute',return_value=outcome) as rerun:
                    if codes=='PPPF':
                        report=self.answers.verify(*args)
                        self.assertEqual((report['replay'],report['status']),('match','failed'))
                    else:
                        with self.assertRaisesRegex(ValueError,'Fresh behavioral results differ'):
                            self.answers.verify(*args)
                    rerun.assert_called_once()

    def test_reject_changes_before_any_execution(self):
        with TemporaryDirectory() as folder,patch.object(behavior,'execute',side_effect=AssertionError):
            f=Path(folder)/'record.json'
            original=self.record('PPPP',self.origin)
            args=f,original['id'],self.p,self.plan,Path(folder)
            for field,value in [('question','other question'),('source',{}),('plan_sha256','0'*64),
                                ('replay','different command'),('generator',{}),('cases',[])]:
                f.write_bytes(core.encode(dict(original,**{field:value})))
                with self.subTest(field=field),self.assertRaises(ValueError):
                    self.answers.verify(*args)
            f.write_bytes(core.encode(original))
            with patch.object(self.answers.identity.inventory_git,'_git',return_value=b'c'*40), \
                    self.assertRaisesRegex(ValueError,'exact generator commit'):
                self.answers.verify(*args)
