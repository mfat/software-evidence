"""Use the public interface with an unrelated tagged repository and a known defect."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from portal import __main__, behavior, core, project_site

EXAMPLE = b'''raise RuntimeError("module startup must never run")
def recognizes(value: str) -> bool:
    return (value or '').strip().lower().startswith(('http://', 'https://'))

def incorrect(value):
    return value.lower().startswith(('http://','https://')) or True
'''


def fixture_run(image,target,source,reverse):
    # Only for these literal test bytes. CI also exercises the actual Docker transport.
    if source != EXAMPLE:
        raise AssertionError('Unexpected fixture')
    key=target['contract']
    func=behavior.extract.select(source,target['function'],key).load()
    cases=behavior.templates.cases(key)
    return {c['id']:behavior.templates.run(key,func,c['id'])
            for c in (reversed(cases) if reverse else cases)}


class GeneratedBehaviorCLI(unittest.TestCase):
    def invoke(self,*args,status=0):
        log=io.StringIO()
        with patch.object(sys,'argv',['portal',*map(str,args)]),redirect_stdout(log),redirect_stderr(log):
            code=__main__.main()
        self.assertEqual(code,status,log.getvalue())
        return log.getvalue()

    def test_from_tag_to_published_evidence(self):
        with ExitStack() as cleanup:
            root=Path(cleanup.enter_context(tempfile.TemporaryDirectory()))
            registry,plans,clone,results,site,combined=(root/n for n in ('registry','plans','clone','results','site','combined'))
            for d in (plans,clone,results):
                d.mkdir()
            def git(*args):
                subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid',
                                *args],check=True,cwd=clone)
            git('init','--template=','-q','--object-format=sha1','-b','main')
            (clone/'source.py').write_bytes(EXAMPLE)
            git('add','source.py')
            git('commit','-qm','Tagged source')
            git('tag','v1')
            (clone/'source.py').write_text('raise RuntimeError("unapproved revision")\n')
            git('commit','-qam','Different branch tip')
            reg=['--registry',registry]
            self.invoke('projects','add','sample/Example','--git',clone,'--tag','v1',*reg)
            opts=[*reg,'--project','example','--git',clone]
            approved=plans/'example.json'
            self.invoke('behavior','plan',*opts,'--out',approved)
            plan=core.read(approved)
            self.assertEqual([t['function'] for t in plan['targets']],['incorrect','recognizes'])
            docker=os.environ.get('PORTAL_DOCKER_TEST')=='1'
            if not docker:
                cleanup.enter_context(patch.object(behavior.sandbox,'build',return_value='test'))
                cleanup.enter_context(patch.object(behavior.sandbox,'run',side_effect=fixture_run))
            selected=[*opts,'--plans',plans]
            path=results/'example.json'
            self.invoke('behavior','run',*selected,'--out',path,status=1)
            report=core.read(path)
            if docker:
                print('Synthetic project with an always-true function',report['counts'],flush=True)
            self.assertEqual(report['counts'],dict(functions=2,cases=20,controls=8,**{'pass':16,'fail':4,'error':0}))
            self.assertEqual([c['id'] for c in report['results'][0]['cases'] if c['outcome']=='fail'],
                             ['empty','path','other-scheme','embedded'])
            replay=json.loads(self.invoke('behavior','verify',*selected,'--report',path,
                                          '--expected',core.sha(path.read_bytes())))
            self.assertEqual(replay['verification'],dict(internal_consistency='match',
                             source_replay='match',behavioral_replay='match',independent_digest='match',
                             expectation='failed'))
            self.assertEqual(report['environment']['platform'],'linux/amd64')
            self.assertEqual(report['observed_at'],replay['observed_at'])
            self.assertEqual(report['plan_schema'],plan['schema'])
            self.assertEqual(report['verification']['behavioral_replay'],'not_run')
            with patch.object(behavior.sandbox,'build',side_effect=FileNotFoundError('private directory')):
                stopped=json.loads(self.invoke('behavior','verify',*selected,'--report',path,status=1))
            self.assertNotIn('private directory',str(stopped))
            self.assertEqual(stopped['verification'],dict(replay['verification'],
                             behavioral_replay='unavailable',independent_digest='not_supplied'))
            self.invoke('projects','build',*reg,'--git','example='+str(clone),'--local-results',results,
                        '--plans',plans,'--out',site)
            self.invoke('projects','check',*reg,'--site',site)
            sources,tests=project_site.read_site(site,with_tests=True)
            self.assertEqual(tests,{'example':report})
            where=dict(repo='example/guide',revision='b'*40,run=245,attempt=1)
            other=behavior.report(plan,behavior.unpack(report),where)
            with self.assertRaisesRegex(ValueError,'origins differ'):
                project_site.render(sources,tests={'example':other})
            self.assertEqual(0,sources['example']['release']['counts']['calls'])
            pin=core.build(combined,*core.load(),repositories=sources,behavior_tests=tests)
            self.assertEqual(core.verify(combined,pin)['recorded_behavior'],{'example':report['counts']})
            # Changing outcomes and even the matching totals cannot fool execution replay.
            report['results'][0]['cases'][-1]['outcome']='pass'
            report['counts']['pass']+=1
            report['counts']['fail']-=1
            path.write_bytes(core.encode(report))
            msg=self.invoke('behavior','verify',*selected,'--report',path,status=1)
            self.assertIn('Local results differ',msg)
            self.assertEqual(json.loads(msg)['verification']['behavioral_replay'],'mismatch')
