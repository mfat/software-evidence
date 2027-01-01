"""A fourth repository goes through the public interface without a code change."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
import shutil
import subprocess
import sys
from portal import core, project_site, projects
from portal.__main__ import main


@skipUnless(shutil.which('git'),'Requires Git')
class Portable(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.registry=self.base/'registered'
        self.site=self.base/'standalone'
        self.clone=self.base/'client'
        self.clone.mkdir()
        self.git('init','--quiet','--template=','--object-format=sha1')
        (self.clone/'entry.py').write_text('import subprocess\nsubprocess.run(["do-not-run"], shell=False)\n')
        (self.clone/'helper.c').write_text('void test(void) { kill(pid, 0); }\n')
        self.git('add','--all')
        self.git('commit','-qm','tagged')
        self.git('tag','v2')
        (self.clone/'entry.py').write_text('print("local edit")\n')
        self.git('commit','-qam','development')
        self.add=['add','Unrelated/Example_Client','--tag','v2','--name','Example client',
                  '--git',self.clone,'--registry',self.registry]
        self.folder=self.site/'example-client'
        self.report=self.folder/'report.json'

    def git(self,*args):
        subprocess.run(['git','-c','user.name=Fixture','-c','user.email=test@example.invalid',*args],
                       cwd=self.clone,check=True)

    def cli(self,*args,fail=False):
        out=StringIO()
        with patch.object(sys,'argv',['portal','projects',*map(str,args)]), redirect_stdout(out), \
                redirect_stderr(out),patch('portal.refresh.github',side_effect=AssertionError('Unexpected HTTP')):
            self.assertEqual(main(),int(fail),out.getvalue())
        return out.getvalue()

    def test_standalone_offline_and_single_record(self):
        self.cli(*self.add,'--out',self.site)
        self.cli(*self.add,fail=True)
        self.cli('check','--registry',self.registry,'--site',self.site)
        self.cli('build','--registry',self.registry,'--git','example-client='+str(self.clone),'--out',self.site)
        report=core.read(self.report)
        self.assertEqual(report['release']['counts']['calls'],2)
        self.assertEqual(report['branch']['counts']['calls'],1)
        self.assertNotIn(b'do-not-run',self.report.read_bytes())
        self.assertNotIn(b'sshpilot',(self.site/'index.html').read_bytes())
        self.assertNotIn(b'flickterm',(self.site/'index.html').read_bytes())
        args=['verify','--project','example-client','--report',self.report,'--git',self.clone]
        self.assertIn('"git": "match"',self.cli(*args))
        self.cli(*args,'--expected','a'*64,fail=True)
        ident=report['release']['calls'][0]['id']
        self.assertIn(ident,self.cli(*args,'--id',ident))
        packet=self.base/'request.json'
        self.cli('request','--report',self.report,'--out',packet)
        self.assertEqual(packet.read_bytes(),(self.folder/'agent.json').read_bytes())
        req=core.read(packet)
        reply=self.base/'reply.json'
        reply.write_bytes(core.encode(dict(request_sha256=core.sha(packet.read_bytes()),
            record_id=req['record']['id'],support=req['record']['line'],
            draft=dict(question='Does an invalid input stop processing?',test_input='Use an empty input.',
                       expected='Check that processing stops.',control='Try a valid input instead.',
                       open='What happens on another platform?'))))
        draft=self.base/'draft.json'
        self.cli('proposal','--request',packet,'--response',reply,'--report',self.report,'--out',draft)
        self.assertEqual(core.read(draft)['publication'],'withheld')
        self.assertEqual(core.read(draft)['proposed_behavior_test'],'not_run')
        self.cli('check','--registry',self.registry,'--site',self.site)

    def test_integrated_catalog_and_tamper_detection(self):
        self.cli(*self.add,'--out',self.site)
        reports=project_site.read_site(self.site,projects.registry(self.registry))
        combined=self.base/'full'
        digest=core.build(combined,*core.load(),repositories=reports)
        result=core.verify(combined,expected=digest,project='example-client',git=self.clone)
        self.assertEqual(result['git'],'match')
        self.assertIn('example-client',result['repositories'])
        index=(combined/'answers.html').read_text()
        self.assertIn('projects/example-client/index.html',index)
        self.assertIn('3 projects',index)
        self.assertFalse((combined/'example-client/trust.md').exists())
        self.assertFalse((combined/'projects/example-client/trust.md').exists())
        catalog=core.read(combined/'catalog.json')['repositories']
        self.assertEqual(core.sha((combined/catalog['path']).read_bytes()),catalog['sha256'])
        raw=(self.folder/'agent.json').read_bytes()
        (self.folder/'agent.json').write_bytes(raw+b' ')
        # Even a newly forged manifest does not make the output reproducible.
        files={p.relative_to(self.site).as_posix():p.read_bytes() for p in self.site.rglob('*') if p.is_file()}
        (self.site/'SHA256SUMS').write_bytes(core.inventory(files))
        self.cli('check','--registry',self.registry,'--site',self.site,fail=True)
        self.cli('build','--registry',self.registry,'--git','other='+str(self.clone),'--out',self.site,fail=True)

    def test_same_site_type_and_pins_required(self):
        self.cli(*self.add,'--out',self.site)
        with self.assertRaises(ValueError):
            core.build(self.site,*core.load())
        config=self.registry/'example-client.json'
        config.write_bytes(core.encode(dict(core.read(config),name='Other name')))
        self.cli('check','--registry',self.registry,'--site',self.site,fail=True)
        self.assertTrue(self.report.exists())
