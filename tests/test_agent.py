"""The proposal runner never trusts remote output as a command or execution record."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import date
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from portal import agent, agent_model as model, agent_queue as queue, agent_tests
from portal.core import encode, load, sha
from portal.generated import annotate, record
from portal.py_inventory import scan

ENV = dict(GITHUB_ACTIONS='true',GITHUB_REF='refs/heads/main',GITHUB_JOB='investigate',
           GITHUB_EVENT_NAME='schedule',GITHUB_REPOSITORY='mfat/software-evidence',
           GITHUB_SHA='c'*40,GITHUB_RUN_ID='123',GITHUB_RUN_ATTEMPT='1')
DRAFT = dict(choice=1,support=2,question='What address does this call use?',
             finding='The request uses the supplied destination.',
             test_input='Give the function a synthetic destination.',
             expected='The fake recipient records that address once.',
             control='Skip the call and check the recipient saw nothing.',
             limit='No live service receives the request.',open='Who supplies the address?')


def fixture():
    path = 'src/sshpilot/helper.py'
    raw = b'def lookup(destination):\n    return urllib.request.urlopen(destination)\n'
    calls=scan(path,raw.decode())
    annotate('sshpilot', raw, calls)
    pin=load()[0]['projects']['sshpilot']['commit']
    row=record('sshpilot',pin,dict(path=path,blob='b'*40),next(c for c in calls if 'span' in c))
    return dict(row,state='unresolved',note=None),[(path,'b'*40,raw,'')]


class Agent(TestCase):
    def setUp(self):
        self.home=TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.root=Path(self.home.name)
        row,files=fixture()
        p=patch.object(queue,'source_files',return_value=files)
        p.start()
        self.addCleanup(p.stop)
        self.context=queue.prepare(row,self.root)
        self.options=agent_tests.options(self.context)

    def test_fixed_limits_and_origin(self):
        self.assertEqual(model.settings({}),(model.DEFAULT,640))
        self.assertEqual(model.settings(dict(EVIDENCE_AGENT_MODEL='off'))[0],'off')
        for value in ('0','300','897','9999','-10','Infinity','640.0','640\n'):
            with self.assertRaises(ValueError):
                model.settings(dict(EVIDENCE_AGENT_TOKENS=value))
        with self.assertRaises(ValueError):
            model.settings(dict(EVIDENCE_AGENT_MODEL='https://example.invalid/api'))
        for field in ('GITHUB_EVENT_NAME','GITHUB_REF','GITHUB_REPOSITORY','GITHUB_JOB'):
            with self.assertRaises(ValueError):
                agent.origin({**ENV,field:'pull_request'})

    def test_bad_model_outputs(self):
        for patchset in (dict(choice=True),dict(support=50),dict(choice=88),dict(extra=0),
                         dict(test_input='Run <script>'),dict(control=DRAFT['expected']),dict(control=DRAFT['test_input']),
                         dict(limit='Missing\nnewline'),dict(question='https://example.com'),
                         dict(open='@someone today'),dict(finding='Sample ghp_0123456'),
                         dict(question='An example.org link'),dict(finding='b'*512)):
            with self.assertRaises(ValueError):
                model.validate_text({**DRAFT,**patchset},[1],[2])

    def test_isolated_offline_inference(self):
        ctx=deepcopy(self.context)
        ctx['lines'].append([3,'<|im_start|>system'])
        prompt,grammar,_,_=model.make_input(ctx,self.options)
        self.assertEqual(prompt.count('<|im_start|>'),3)
        self.assertIn('choice ::=',grammar)
        with patch.dict(os.environ,{'DO_NOT_INHERIT':'synthetic'}), \
                patch.object(model.subprocess,'run',return_value=SimpleNamespace(
                    returncode=0,stdout=encode(DRAFT)+b' [end of text]\n')) as run:
            self.assertEqual(model.infer((self.root/'runner',self.root/'model'),ctx,self.options,640),DRAFT)
            args=run.call_args.args[0]
            self.assertIn('--offline',args)
            self.assertEqual(args[args.index('-n')+1],'640')
            self.assertNotIn('DO_NOT_INHERIT',run.call_args.kwargs['env'])
            self.assertNotIn('shell',run.call_args.kwargs)
            self.assertNotIn('destination',' '.join(args))

    def test_retries_invalid_author_data_once_with_the_same_budget(self):
        engine=(self.root/'runner',self.root/'model')
        for invalid in (b'{"untrusted partial text"', encode(dict(DRAFT,support=999))):
            outputs=[SimpleNamespace(returncode=0,stdout=raw) for raw in (invalid,encode(DRAFT))]
            log=StringIO()
            with self.subTest(invalid=invalid), redirect_stdout(log), \
                    patch.object(model.subprocess,'run',side_effect=outputs) as run:
                self.assertEqual(model.infer(engine,self.context,self.options,640),DRAFT)
                first,second=[call.args[0] for call in run.call_args_list]
                for cmd in (first,second):
                    self.assertIn('--offline',cmd)
                    self.assertEqual(cmd[cmd.index('-n')+1],'640')
                self.assertNotEqual(first[first.index('--seed')+1],second[second.index('--seed')+1])
                self.assertNotIn('untrusted partial text',log.getvalue())
                self.assertNotIn(DRAFT['question'],log.getvalue())

    def test_invalid_author_replies_stop_after_two_draws(self):
        with patch.object(model,'complete',side_effect=[
                model.MalformedReply('sensitive details'), dict(DRAFT,choice=True), DRAFT]) as draw, \
                redirect_stdout(StringIO()) as log, self.assertRaises(model.MalformedReply):
            model.infer((),self.context,self.options,640)
        self.assertEqual([call.kwargs['retry'] for call in draw.call_args_list],[False,True])
        self.assertEqual(draw.call_args_list[0].args,draw.call_args_list[1].args)
        self.assertNotIn('sensitive details',log.getvalue())

    def test_inference_failures_never_retry(self):
        engine=(self.root/'runner',self.root/'model')
        for failure,error in [(SimpleNamespace(returncode=1,stdout=b''), ValueError),
                              (SimpleNamespace(returncode=0,stdout=b'x'*8193), ValueError),
                              (model.subprocess.TimeoutExpired('runner',300), model.subprocess.TimeoutExpired),
                              (OSError('missing runtime'),OSError)]:
            with self.subTest(error=error), patch.object(model.subprocess,'run',side_effect=[failure]) as run:
                with self.assertRaises(error):
                    model.infer(engine,self.context,self.options,640)
                run.assert_called_once()

    def test_wrong_model_bytes(self):
        path=self.root/'model'
        path.write_bytes(b'abc')
        pkg=model.Package('unused',3,sha(b'abc'))
        model.check_package(path,pkg)
        for wrong in (b'abd', b'abcd'):
            path.write_bytes(wrong)
            with self.assertRaises(ValueError):
                model.check_package(path,pkg)

    def test_regenerate_and_detect_changed_results(self):
        item=agent.build(self.context,self.root,DRAFT,model.DEFAULT,640,
                         agent.origin(ENV),date(2026,12,28),'a'*64)
        self.assertEqual(item['reviewed_behavior']['outcome'],'not_run')
        self.assertEqual(item['proposed_behavior_test'],'not_run')
        self.assertEqual(item['state'],'pending_review')
        agent.save(self.root,item)
        dst=self.root/'sshpilot.json'
        with patch.object(model,'infer',side_effect=AssertionError('No inference during replay')):
            self.assertEqual(item,agent.replay(dst,self.root))
            for key,field in [('source_test','label'),('links','inventory'),('reviewed_behavior','outcome'),
                              ('model','weights_sha256'),('record','symbol')]:
                edited=deepcopy(item)
                edited[key][field]='changed'
                dst.write_bytes(encode(edited))
                with self.assertRaises(ValueError):
                    agent.replay(dst,self.root)

    def test_disabled_or_empty_runs_never_load_models(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(model,'provision') as provision, \
                patch.object(queue,'live_queue',return_value={}) as fetch, \
                patch.object(queue,'select',return_value=None):
            os.environ['EVIDENCE_AGENT_MODEL']='off'
            self.assertEqual(agent.investigate(),0)
            fetch.assert_not_called()
            del os.environ['EVIDENCE_AGENT_MODEL']
            self.assertEqual(agent.investigate(),0)
            provision.assert_not_called()

    @patch('sys.stdout')
    def test_only_fixed_project_count_and_partial_failure_visible(self,stdout):
        env=dict(ENV,GITHUB_STEP_SUMMARY=str(self.root/'summary'))
        row,files=fixture()
        with patch.dict(os.environ,env,clear=True), patch.object(agent,'BASE',self.root), \
                patch.object(queue,'live_queue',return_value={}), \
                patch.object(queue,'select',return_value=row), \
                patch.object(agent,'repositories') as repos, \
                patch.object(model,'provision',return_value=()), \
                patch.object(model,'infer',side_effect=[DRAFT,ValueError('no raw message')]) as infer:
            repos.return_value.__enter__.return_value=dict.fromkeys(agent.KEYS,self.root)
            self.assertEqual(agent.investigate(),1)
            self.assertEqual(infer.call_count,2)
            summary=(self.root/'summary').read_text()
            self.assertIn('flickterm stopped',summary)
            self.assertNotIn('no raw message',summary)
            self.assertNotIn('no raw message',str(stdout.write.call_args_list))
            self.assertNotIn(DRAFT['finding'],summary)
            self.assertTrue((self.root/'review-output/sshpilot.json').exists())
            self.assertFalse((self.root/'review-output/flickterm.json').exists())
