"""Exercise data-only authoring through the CLI, container boundary and public catalog."""
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import behavior as b, behavior_agent as agent, core, project_site
from tests import test_behavior_cli as cli
from tests.test_behavior_plan import entry

# The second example incorrectly accepts 'off'. The rest of the module must never run.
SOURCE = b'''raise RuntimeError("module startup")
def enabled(value: str) -> bool:
    return value.strip().lower() != 'false'
def norm(text):
    return text.strip().lower()
def unsupported(text):
    return open(text)
def numeric(value: int):
    return value
'''
PAIRS = [
    dict(input='padded-true',expect='true',control='text-false',control_expect='false'),
    dict(input='on',expect='true',control='off',control_expect='false')
]


def fixture_run(image,target,source,reverse):
    if source!=SOURCE or 'pairs' not in target:
        raise AssertionError('Unexpected synthetic input')
    fn=b.extract.select(source,target['function'],target['contract']).load()
    pairs=target['pairs']
    ids=[c['id'] for c in agent.vectors.cases(pairs)]
    return {k:agent.vectors.run(pairs,fn,k) for k in (reversed(ids) if reverse else ids)}


class AgentExamples(TestCase):
    invoke=cli.GeneratedBehaviorCLI.invoke

    def setUp(self):
        self.project=dict(id='demo',name='Demo',repo='sample/Demo',tag='v1',commit='a'*40,roots=['.'])
        self.files=[entry('options.py',SOURCE.decode())]
        self.t=b.chosen(self.project,self.files,'options.py:enabled')
        self.packet=agent.request(self.project,self.t)
        self.reply=dict(request_sha256=core.sha(core.encode(self.packet)),pairs=deepcopy(PAIRS))
        self.doc=agent.draft(self.project,self.t,self.packet,self.reply)

    def test_only_compatible_functions_and_no_implicit_execution(self):
        with patch.object(b.sandbox,'build',side_effect=AssertionError), \
                patch.object(b.extract._Selection,'load',side_effect=AssertionError):
            self.assertEqual([t['function'] for t in b.candidates(self.project,self.files)],['enabled','norm'])
            for name in ('unsupported','numeric','missing'):
                with self.assertRaises(ValueError):
                    b.chosen(self.project,self.files,'options.py:'+name)
            self.assertNotIn('raise RuntimeError',repr(self.packet))
            self.assertTrue(self.packet['source_url'].endswith('options.py#L2-L3'))
            self.assertEqual(self.doc['state'],'pending_review')
            self.assertEqual(self.doc['execution'],'not_run')
            with self.assertRaises(ValueError):
                b.discover(self.project,self.files)
            plan=b.discover(self.project,self.files,drafts=[self.doc])
            self.assertEqual(len(plan['targets']),1)
            self.assertEqual(b.approved_sources(plan,self.project,self.files),{'options.py':SOURCE})
            with self.assertRaises(ValueError):
                b.validate_plan(self.doc,self.project)

    def test_unchanged_request_and_distinct_control_required(self):
        for wrong in [dict(self.reply,command='run'),dict(self.reply,target='other'),
                      dict(self.reply,request_sha256='f'*64),dict(self.reply,pairs=[]),
                      dict(self.reply,pairs=[dict(PAIRS[0],expect='false')]),
                      dict(self.reply,pairs=[dict(PAIRS[0],input='unknown')])]:
            with self.subTest(change=wrong),self.assertRaises(ValueError):
                agent.draft(self.project,self.t,self.packet,wrong)
        for wrong in [dict(self.packet,instructions='changed'),dict(self.packet,vocabulary={}),
                      dict(self.packet,target=dict(self.t,line=3))]:
            # Even a new digest cannot substitute a different question.
            with self.assertRaises(ValueError):
                agent.draft(self.project,self.t,wrong,dict(self.reply,request_sha256=core.sha(core.encode(wrong))))
        with self.assertRaises(ValueError):
            agent.draft(self.project,dict(self.t,function='norm'),self.packet,self.reply)

    def test_cannot_retarget_a_draft_or_change_the_controls(self):
        for path,key,value in [
                ([], 'execution','pass'),(['target'],'line',4),
                (['target','proposal'],'reply_sha256','f'*64),
                (['target','proposal','pairs',0],'control','empty'),
                (['target','cases',0],'expected','false'),(['target','cases',1],'control',False)]:
            doc=deepcopy(self.doc)
            dest=doc
            for component in path:
                dest=dest[component]
            dest[key]=value
            with self.assertRaises(ValueError):
                b.discover(self.project,self.files,drafts=[doc])
        with self.assertRaises(ValueError):
            b.discover(self.project,self.files,drafts=[self.doc]*2)
        with self.assertRaises(ValueError):
            b.discover(dict(self.project,commit='e'*40),self.files,drafts=[self.doc])
        with self.assertRaises(ValueError):
            b.discover(self.project,[entry('options.py',SOURCE.decode()+'\n')],drafts=[self.doc])
        with self.assertRaises(ValueError):
            b.discover(self.project,self.files,only=['options.py:norm'],examples_only=True,drafts=[self.doc])

    def test_only_validated_ids_cross_the_boundary(self):
        plan=b.discover(self.project,self.files,drafts=[self.doc])
        with patch.object(b,'release_files',return_value=self.files), \
                patch.object(b.sandbox,'build',return_value='example'), \
                patch.object(b.sandbox,'run',side_effect=fixture_run) as run:
            result=b.execute(plan,self.project)
            self.assertEqual(result['states'],['PPPF'])
            sent=run.call_args.args[1]
            self.assertEqual(set(sent),set(b.FIELDS)|{'pairs'})
            self.assertEqual(sent['pairs'],PAIRS)
            report=b.report(plan,result)
            self.assertEqual(b.unpack(report),result)
            report['results'][0]['proposal']['pairs'][0]['expect']='false'
            with self.assertRaises(ValueError):
                b.unpack(report)
            plan['targets'][0]['proposal']['pairs'][1]['input']='beta'
            with self.assertRaises(ValueError):
                b.execute(plan,self.project)
            run.assert_called_once()

    def test_from_agent_request_to_isolated_run_and_site(self):
        with ExitStack() as stack:
            root=Path(stack.enter_context(TemporaryDirectory()))
            reg,plans,app,results,site=(root/n for n in ('registry','plans','app','results','site'))
            for path in (app,plans,results):
                path.mkdir()
            def git(*args):
                subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid',
                                *args],check=True,cwd=app)
            git('init','--template=','-q','--object-format=sha1','-b','main')
            (app/'options.py').write_bytes(SOURCE)
            git('add','options.py')
            git('commit','-qm','Selected tag')
            git('tag','v1')
            (app/'options.py').write_bytes(b'raise AssertionError()')
            git('commit','-qam','New branch tip')
            self.invoke('projects','add','sample/Demo','--git',app,'--tag','v1','--registry',reg)
            opts=['--registry',reg,'--project','demo','--git',app]
            q,r,draft=(root/n for n in ('request.json','reply.json','draft.json'))
            with patch.object(b.sandbox,'build',side_effect=AssertionError), \
                    patch.object(b.extract._Selection,'load',side_effect=AssertionError):
                names=json.loads(self.invoke('behavior','candidates',*opts))
                self.assertEqual([t['selector'] for t in names['targets']],['options.py:enabled','options.py:norm'])
                self.invoke('behavior','request',*opts,'--target','options.py:enabled','--out',q)
                digest=core.sha(q.read_bytes())
                cmd=['behavior','propose',*opts,'--request',q,'--reply',r,'--out',draft]
                for bad in [b'{"pairs":[], "pairs":[]}', b'{}',b' '*65537]:
                    r.write_bytes(bad)
                    self.invoke(*cmd,status=1)
                    self.assertFalse(draft.exists())
                reply=dict(request_sha256=digest,pairs=PAIRS)
                r.write_text(json.dumps(reply,indent=2))
                self.invoke(*cmd)
                self.assertFalse(any(plans.iterdir()))
                self.invoke('behavior','plan',*opts,'--proposal',draft,'--examples-only',
                            '--out',plans/'demo.json')
            docker=os.environ.get('PORTAL_DOCKER_TEST')=='1'
            if not docker:
                stack.enter_context(patch.object(b.sandbox,'build',return_value='example'))
                stack.enter_context(patch.object(b.sandbox,'run',side_effect=fixture_run))
            selected=[*opts,'--plans',plans]
            f=results/'demo.json'
            self.invoke('behavior','run',*selected,'--out',f,status=1)
            self.invoke('behavior','verify',*selected,'--report',f)
            data=core.read(f)
            if docker:
                print('Paired examples caught deliberate control failure',data['counts'],flush=True)
            self.assertEqual(data['counts'],{'pass':3,'fail':1,'error':0,'functions':1,'cases':4,'controls':2})
            self.invoke('projects','build','--registry',reg,'--git','demo='+str(app),'--out',site,
                        '--local-results',results,'--plans',plans)
            self.invoke('projects','check','--site',site,'--registry',reg)
            reports,tests=project_site.read_site(site,with_tests=True)
            self.assertEqual(tests['demo'],data)
            combined=root/'combined'
            pin=core.build(combined,*core.load(),repositories=reports,behavior_tests=tests)
            self.assertEqual(core.verify(combined,pin)['recorded_behavior']['demo'],data['counts'])
            for key,raw in [('request',q.read_bytes()),('reply',core.encode(reply))]:
                name='behavior-'+digest+'.'+key+'.json'
                self.assertEqual((site/'demo'/name).read_bytes(),raw)
                self.assertEqual((combined/'projects/demo'/name).read_bytes(),raw)
            (site/'demo'/name).write_bytes(b'{}')
            self.invoke('projects','check','--site',site,'--registry',reg,status=1)
