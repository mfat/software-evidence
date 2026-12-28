"""Exercise the data boundary without ever opening a display on the test host."""
from copy import deepcopy
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import desktop as d
from portal.core import decode, encode, load, sha
from probes import desktop_flickterm, desktop_sshpilot


class Desktops(TestCase):
    def setUp(self):
        self.origin=dict(job='probes',repo='mfat/software-evidence',revision='d'*40,run=169,attempt=1)
        self.projects=load()[0]['projects']
        self.results={k:dict(checked=[s[0] for s in pin['steps']],outcome='pass',stage='complete')
                      for k,pin in d.PINS.items()}

    def test_order_and_classification(self):
        self.assertEqual(tuple(self.results['sshpilot']['checked']),desktop_sshpilot.CASES)
        self.assertEqual(tuple(self.results['flickterm']['checked']),desktop_flickterm.CASES)
        for k, v in self.results.items():
            self.assertEqual(d.outcomes(k,v),['pass']*5)
            for edit in [dict(checked=v['checked'][1:]),dict(checked=[]),dict(stage='waiting'),
                         dict(checked=v['checked'][::-1]),dict(log='hello'),dict(outcome='error'),
                         dict(outcome='skip'),dict(stage='bad/command')]:
                with self.subTest(edit=edit), self.assertRaises(ValueError):
                    d.outcomes(k,dict(v,**edit))

    def test_failed_and_unrun_steps_do_not_make_claims(self):
        for kind in ('fail','error'):
            self.results['sshpilot']=dict(checked=['startup'],outcome=kind,stage='enter-fullscreen')
            receipt=d.receipt(self.origin,self.results)
            files={}
            ref=d.publish(files,receipt,self.origin,self.projects)
            self.assertEqual(sha(files[d.PATH]),ref['sha256'])
            self.assertEqual(sha(files[d.PAGE]),ref['page_sha256'])
            rows=decode(files[d.PATH])['projects']['sshpilot']['cases']
            self.assertEqual([r['outcome'] for r in rows],['pass',kind]+['not_run']*3)
            self.assertTrue(rows[0]['observation'])
            for step,row in zip(d.PINS['sshpilot']['steps'][1:],rows[1:],strict=True):
                self.assertIsNone(row['observation'])
                self.assertNotIn(step[2].encode(),files[d.PAGE])

    def test_wrong_build_pins_and_disagreement_are_rejected(self):
        receipt=d.receipt(self.origin,self.results)
        digest=sha(encode(receipt))
        self.assertEqual(d.agree(receipt,digest),receipt)
        for field in ('assets','programs','results','origin','plan_sha256','schema'):
            changed=dict(receipt,**{field:{}})
            with self.assertRaises(ValueError):
                d.agree(changed,digest)
            with self.assertRaises(ValueError):
                d.publish({},changed,self.origin,self.projects)
        changed=deepcopy(self.projects)
        changed['sshpilot']['commit']='a'*40
        with self.assertRaises(ValueError):
            d.publish({},receipt,self.origin,changed)
        with self.assertRaises(ValueError):
            d.publish({},receipt,dict(self.origin,attempt=2),self.projects)

    def test_private_runtime_has_no_host_mounts_or_credentials(self):
        for key in d.PINS:
            cmd=d.command(key,'sample')
            for flag in ['--read-only','--cap-drop=ALL','--network=none','--user=12000:12000',
                         '--security-opt=no-new-privileges','--pull=never','--rm']:
                self.assertIn(flag,cmd)
            for arg in cmd:
                self.assertFalse(arg.startswith(('--mount','--volume','-v','--privileged','--env')))
            self.assertIn(d.PINS[key]['sha256'],cmd)

    def test_bad_bytes_never_start_docker_or_open_a_window(self):
        with TemporaryDirectory() as temp, patch.object(d.subprocess,'run') as run:
            path=Path(temp)/'app'
            path.write_bytes(b'sample')
            with patch.dict(d.PINS['sshpilot'],size=6):
                with self.assertRaisesRegex(ValueError,'hash mismatch'):
                    d.exercise('sshpilot',path)
            run.assert_not_called()

    def test_timeout_cleans_up_and_wrong_transcript_is_rejected(self):
        with TemporaryDirectory() as temp, patch.object(d.subprocess,'run') as run, \
                patch.dict(d.PINS['sshpilot'],size=6,sha256=sha(b'sample')):
            path=Path(temp)/'app'
            path.write_bytes(b'sample')
            run.return_value=subprocess.CompletedProcess([],0,stdout=encode(self.results['flickterm']))
            with self.assertRaises(ValueError):
                d.exercise('sshpilot',path)
            run.reset_mock()
            run.side_effect=[subprocess.TimeoutExpired('docker',285),None]
            with self.assertRaises(subprocess.TimeoutExpired):
                d.exercise('sshpilot',path)
            first, last=run.call_args_list
            argv=first.args[0]
            self.assertEqual(last.args[0],['docker','rm','-f',argv[argv.index('--name')+1]])

    def test_shell_requires_two_fresh_responses_before_typing_once(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            response=root/'.pilot-focus-7'
            events=[]
            clock=[0.]
            class UI:
                def key(self,key):
                    events.append(key)
                    if key=='ctrl+g':
                        response.write_bytes(b'7\n')
                    elif key=='Return':
                        (root/'.pilot-first').write_bytes(b'7\n')

                def type(self,command):
                    events.append(command)

                def wait(self,predicate,label,timeout=8):
                    for _ in range(30):
                        if predicate():
                            return
                        clock[0]+=.1
                    raise TimeoutError(label)

            # A response left behind by the previous tab selection cannot count.
            response.write_bytes(b'7\n')
            with patch.object(desktop_sshpilot.time,'monotonic',side_effect=lambda: clock[0]):
                desktop_sshpilot._send(UI(),root,'first','7')
                self.assertGreaterEqual(clock[0],.55)
                self.assertEqual(events,['ctrl+g','ctrl+g','pilotfirst','Return'])
                events.clear()
                with self.assertRaisesRegex(TimeoutError,'keyboard-second'):
                    desktop_sshpilot._send(UI(),root,'second','8')
                self.assertEqual(set(events),{'ctrl+g'})
