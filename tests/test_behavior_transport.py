"""Synthetic worker packets and mocked Docker transports. Never start the daemon."""
import base64
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import subprocess
import sys
import tarfile
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

from portal import behavior, behavior_cases, behavior_container as container, behavior_extract
from portal.core import BASE, decode, encode, sha

if sys.platform != 'win32':
    from portal import behavior_worker as worker
else:
    worker = None


SOURCE = b"""raise RuntimeError('module executed')
def web(text: str) -> bool:
    return text.lower().strip().startswith(('http://','https://'))
"""
TARGET = dict(sha256=sha(SOURCE), function='web', contract='web-address',
              dependencies=['bool','str'], line=2, end=3)
IMAGE = 'sha256:'+'c'*64


def packet(reverse=False):
    return dict(target=TARGET.copy(), source=base64.b64encode(SOURCE).decode('ascii'), reverse=reverse)


class Container(TestCase):
    def test_only_pinned_worker_and_recipe_enter_build(self):
        programs=behavior.programs()
        self.assertRegex(container.IMAGE,r'^python:3\.12-slim@sha256:[0-9a-f]{64}$')
        raw=container.context(programs)
        self.assertEqual(raw,container.context(programs))
        with tarfile.open(fileobj=BytesIO(raw),mode='r:') as archive:
            self.assertEqual(archive.getnames(),['Dockerfile','behavior_extract.py',
                                                'behavior_cases.py','behavior_vectors.py','behavior_worker.py'])
            for f in archive:
                self.assertTrue(f.isfile())
                self.assertEqual(f.mode,0o444)
                content=archive.extractfile(f).read()
                if f.name=='Dockerfile':
                    self.assertEqual(content,container.RECIPE.encode('ascii'))
                    self.assertIn('FROM '+container.IMAGE,container.RECIPE)
                    self.assertIn('USER 65534:65534',container.RECIPE)
                    self.assertIn('["python3","-I","-B","-S","/worker/behavior_worker.py"]',container.RECIPE)
                else:
                    self.assertEqual(content,(BASE/'portal'/f.name).read_bytes())
        self.assertNotIn(SOURCE,raw)
        with patch.object(container.subprocess,'run') as runner:
            for name in container.MODULES:
                altered={**programs,'portal/'+name:'0'*64}
                with self.assertRaisesRegex(ValueError,'Worker changed'):
                    container.build(altered)
            runner.assert_not_called()

    def test_build_pins_image_identity(self):
        programs=behavior.programs()
        for name in (IMAGE,'repo:latest','--network=host','sha256:'+64*'g',IMAGE+'  trailing'):
            def build(argv,**options):
                self.assertEqual(argv[:4],['docker','build','--platform=linux/amd64','--network=none'])
                self.assertEqual(argv[-1],'-')
                self.assertTrue(options['check'])
                self.assertEqual(options['input'],container.context(programs))
                Path(argv[argv.index('--iidfile')+1]).write_text(name+'\n',encoding='ascii')
            with self.subTest(name=name), patch.object(container.subprocess,'run',side_effect=build):
                if name==IMAGE:
                    self.assertEqual(container.build(programs),IMAGE)
                else:
                    with self.assertRaisesRegex(ValueError,'image identity'):
                        container.build(programs)

    def test_runtime_restricts_permissions_and_sends_only_the_selected_packet(self):
        observed={c['id']:'pass' for c in behavior_cases.cases('web-address')}
        with patch.dict('os.environ',GITHUB_TOKEN='sensitive-test-value'), \
                patch.object(container.subprocess,'run') as runner:
            runner.return_value.stdout=encode(observed)
            self.assertEqual(container.run(IMAGE,TARGET,SOURCE,True),observed)
        args,kwargs=runner.call_args
        cmd=args[0]
        self.assertEqual(cmd[:2],['docker','run'])
        self.assertEqual(cmd[-1],IMAGE)
        self.assertRegex(cmd[cmd.index('--name')+1],r'^behavior-[0-9a-f]{20}$')
        self.assertTrue(kwargs['check'])
        self.assertEqual(kwargs['stderr'],subprocess.DEVNULL)
        self.assertEqual(decode(kwargs['input']),packet(True))
        self.assertNotIn(b'sensitive-test-value',kwargs['input'])
        self.assertNotIn('sensitive-test-value',' '.join(cmd))
        for option in ('--network=none','--read-only','--cap-drop=ALL','--pull=never',
                       '--user=65534:65534','--security-opt=no-new-privileges','--pids-limit=16',
                       '--memory=320m','--cpus=1','--rm','--init','-i','--platform=linux/amd64',
                       '--ulimit','core=0:0','--tmpfs','/tmp:rw,noexec,nosuid,nodev,mode=1777,size=8m'):
            self.assertIn(option,cmd)
        for argument in cmd:
            self.assertFalse(argument.startswith(('--mount','--volume','-v','--privileged',
                                                  '--env','-e','--device','--cap-add')))

    def test_source_and_malformed_output_guards(self):
        with patch.object(container.subprocess,'run') as runner:
            for image in ('python:latest','--privileged','sha256:'+'1'*63,IMAGE+' suffix'):
                with self.subTest(image=image), self.assertRaises(ValueError):
                    container.run(image,TARGET,SOURCE,False)
            large=b'x'*(1024**2+1)
            for target,raw in [(TARGET,SOURCE+b'#'),(dict(TARGET,sha256=sha(large)),large)]:
                with self.assertRaises(ValueError):
                    container.run(IMAGE,target,raw,False)
            runner.assert_not_called()
            for output in (b'',b'{}'+4095*b' ',b'{',b'INVALID',b'{"a":"pass","a":"fail"}'):
                runner.return_value.stdout=output
                with self.assertRaises(ValueError):
                    container.run(IMAGE,TARGET,SOURCE,False)

    def test_reject_incomplete_or_unsupported_labels_before_receipt(self):
        project=dict(id='demo',name='Demo',repo='example/demo',commit='c'*40,tag='v1',roots=['.'])
        entries=[('demo.py','b'*40,SOURCE,'')]
        plan=behavior.discover(project,entries)
        labels={row['id']:'pass' for row in behavior_cases.cases('web-address')}
        first=next(iter(labels))
        with patch.object(behavior,'release_files',return_value=entries), \
                patch.object(container,'build',return_value=IMAGE), patch.object(container,'run') as run:
            for broken in [None,{},[first],dict(labels,unexpected='pass'),dict(labels,**{first:'skipped'})]:
                run.return_value=broken
                with self.assertRaises(ValueError):
                    behavior.execute(plan,project)

    def test_timeout_removes_only_this_container(self):
        with patch.object(container.subprocess,'run',side_effect=[
                subprocess.TimeoutExpired('docker',75),subprocess.CompletedProcess([],0)]) as runner:
            with self.assertRaises(subprocess.TimeoutExpired):
                container.run(IMAGE,TARGET,SOURCE,False)
            launch,cleanup=runner.call_args_list
            cmd=launch.args[0]
            self.assertEqual(cleanup.args[0],['docker','rm','-f',cmd[cmd.index('--name')+1]])
            self.assertEqual(cleanup.kwargs['stdin'],subprocess.DEVNULL)
            self.assertFalse(cleanup.kwargs['check'])


@skipUnless(worker,'The Linux worker requires resource')
class Worker(TestCase):
    def test_load_synthetic_unit_only_and_reject_modified_inputs(self):
        ident=behavior_cases.cases('web-address')[0]['id']
        self.assertEqual(worker.execute(packet(),behavior_extract,behavior_cases,ident),'pass')
        for edits in [dict(sha256='0'*64),dict(line=3),dict(end=6),dict(dependencies=[])]:
            changed=packet()
            changed['target'].update(edits)
            with self.assertRaises(ValueError):
                worker.execute(changed,behavior_extract,behavior_cases,ident)
        with self.assertRaises(ValueError):
            worker.execute(dict(packet(),source='!'),behavior_extract,behavior_cases,ident)
        with patch.object(behavior_cases,'run',return_value='private-output'), \
                self.assertRaisesRegex(ValueError,'Unexpected result'):
            worker.execute(packet(),behavior_extract,behavior_cases,ident)

    def invoke(self,argv,reverse=False,uid=65534,isolated=1):
        # Replace the worker's module bindings, never the host process limits or real sys.path.
        raw=encode(packet(reverse))
        fake_sys=SimpleNamespace(version_info=(3,12),flags=SimpleNamespace(isolated=isolated),
                                 path=[],stdin=SimpleNamespace(buffer=BytesIO(raw)),
                                 argv=['worker.py',*argv],executable='/python')
        modules={'behavior_cases':behavior_cases,'behavior_extract':behavior_extract}
        with patch.object(worker,'sys',fake_sys), patch.dict(sys.modules,modules), \
                patch.object(worker,'os',SimpleNamespace(getuid=lambda:uid)), \
                redirect_stdout(StringIO()) as stream:
            worker.main()
        return stream.getvalue()

    def test_child_limits_and_unknown_cases(self):
        case=behavior_cases.cases('web-address')[0]['id']
        with patch.object(worker.resource,'setrlimit') as limit, \
                patch.object(worker,'execute',return_value='pass') as execute:
            for args in (['unknown'],[case,'other']):
                with self.assertRaises(ValueError):
                    self.invoke(args)
            for options in (dict(uid=0),dict(isolated=0)):
                with self.assertRaises(ValueError):
                    self.invoke([case],**options)
            limit.assert_not_called()
            execute.assert_not_called()
            self.assertEqual(self.invoke([case]),'pass\n')
            limit.assert_any_call(worker.resource.RLIMIT_CPU,(2,3))
            limit.assert_any_call(worker.resource.RLIMIT_AS,(192*1024**2,)*2)
            execute.assert_called_once_with(packet(),behavior_extract,behavior_cases,case)

    def test_fresh_isolated_process_per_case_and_no_leaked_output(self):
        cases=[r['id'] for r in behavior_cases.cases(TARGET['contract'])]
        for reverse in (False,True):
            outcomes=[subprocess.TimeoutExpired('worker',4),subprocess.CompletedProcess([],1,b'pass\n'),
                      subprocess.CompletedProcess([],0,b'pass\nprivate-output'),
                      subprocess.CompletedProcess([],0,b'fail\n')]
            outcomes += [subprocess.CompletedProcess([],0,b'pass\n')]*(len(cases)-len(outcomes))
            with patch.object(worker.subprocess,'run',side_effect=outcomes) as runner:
                output=self.invoke([],reverse=reverse)
            ids=cases[::-1] if reverse else cases
            self.assertNotIn('private-output',output)
            expected=['error','error','error','fail']+['pass']*(len(cases)-4)
            self.assertEqual(decode(output.encode()),dict(zip(ids,expected,strict=True)))
            for ident,call in zip(ids,runner.call_args_list,strict=True):
                self.assertEqual(call.args[0],['/python','-I','-B','-S',worker.__file__,ident])
                self.assertEqual(call.kwargs['input'],encode(packet(reverse)))
                self.assertEqual(call.kwargs['timeout'],4)
                self.assertEqual(call.kwargs['stderr'],subprocess.DEVNULL)
