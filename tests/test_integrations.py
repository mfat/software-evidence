"""Only allowlisted local services can back an integration claim."""
from copy import deepcopy
from pathlib import Path
import os
from subprocess import TimeoutExpired
from unittest import TestCase
from unittest.mock import patch

from portal import agent_behavior as runner, agent_claims, agent_page, case_plans, matrix
from portal.core import BASE, encode, sha
from tests.test_agent_page import measured
from tests.test_automatic_page import entry, render


class IntegrationContract(TestCase):
    def test_targets_and_aggregate_checks_match(self):
        daily = dict(case_plans.daily_drivers())
        for plan in case_plans.PLANS.values():
            if 'integration' not in plan:
                continue
            adapter = daily[plan['record']]
            self.assertEqual(case_plans.compile_flags(plan),case_plans.compile_flags(adapter))
            record = dict(adapter['record'],id=plan['record'])
            ctx = dict(record=record,filesha256=plan['filesha256'])
            receipt = {record['id']:dict(outcome='pass',driver_sha256=plan['driver_sha256'])}
            result = agent_claims.published_behavior(ctx,receipt)
            self.assertEqual(result['integration'],plan['integration'])
            self.assertEqual(agent_claims.observations(dict(record=record,reviewed_behavior=result))['observed'],
                             plan['facts'])
            receipt[record['id']]['driver_sha256']='0'*64
            with self.assertRaises(ValueError):
                agent_claims.published_behavior(ctx,receipt)

    def test_mismatched_or_unbound_driver_never_launches(self):
        plan = case_plans.PLANS['guardbegin']
        with patch.object(runner,'TemporaryDirectory') as temp:
            for edit in [dict(target=True), dict(target=2), dict(integration='bus'),
                         dict(integration=None),dict(driver='probes/integration_bus.c')]:
                with self.subTest(edit=edit), self.assertRaises(ValueError):
                    runner._exercise(dict(plan,**edit),b'',b'')
            temp.assert_not_called()

    def test_plan_loader_checks_kind_even_when_repinning(self):
        for edit in [dict(integration='unknown'), dict(project='sshpilot'), dict(target=False),
                     dict(driver='probes/integration_guard.c'),dict(family='plugins')]:
            plans = deepcopy(case_plans.PLANS)
            plans['shortcutbus'].update(edit)
            with patch.object(case_plans,'read',return_value=plans), \
                    patch.object(case_plans,'PLAN_SHA256',sha(encode(plans))), self.assertRaises(ValueError):
                case_plans.load_plans()

    def test_real_bus_is_disposable_and_no_ambient_settings_leak(self):
        plan = case_plans.PLANS['shortcutbus']
        with patch.object(runner.sys,'platform','linux'), \
                patch.dict(os.environ,DBUS_SESSION_BUS_ADDRESS='external',PKG_CONFIG_PATH='external',
                           SSH_AUTH_SOCK='external',GITHUB_TOKEN='external'), \
                patch.object(runner,'_gio_flags',return_value=['-lgio-2.0']), \
                patch.object(runner,'_integration_process',return_value=0) as invoke:
            self.assertEqual(runner._exercise(plan,b'',b'',(0,0,1)),'pass')
        compile_call, run_call = invoke.call_args_list
        self.assertEqual(compile_call.args[0][-1],'-lgio-2.0')
        argv,root,env = run_call.args
        self.assertEqual(argv,['dbus-run-session','--',str(root/'check'),'0','0','1'])
        self.assertNotIn('external',env.values())
        self.assertEqual(Path(env['HOME']),root)
        self.assertFalse(root.exists())

    def test_timeout_reaps_private_process_group(self):
        with patch.object(runner.subprocess,'Popen') as start, patch.object(runner.os,'killpg') as stop:
            child = start.return_value.__enter__.return_value
            child.pid=123
            child.wait.side_effect=[TimeoutExpired('tool',25),-9]
            with self.assertRaises(TimeoutExpired):
                runner._integration_process(['tool'],BASE,{})
            self.assertTrue(start.call_args.kwargs['start_new_session'])
            stop.assert_called_once_with(123,runner.signal.SIGKILL)
            self.assertEqual(child.wait.call_count,2)

    def test_cannot_skip_simulations_on_either_publishing_job(self):
        with patch.object(matrix,'cases') as cases:
            for job in ('regenerate','probes'):
                with patch.dict(os.environ,GITHUB_JOB=job), \
                        patch('sys.argv',['matrix','--actions','--integration-only']), self.assertRaises(ValueError):
                    matrix.main()
            cases.assert_not_called()

    def test_portable_and_public_labels_distinguish_local_integrations(self):
        packet = measured()
        packet['behavior'].update(integration='openssh',limit='Only the OpenSSH parser ran.')
        html = agent_page.render(dict(sshpilot=packet,flickterm=None)).decode()
        self.assertIn('Preview local integration results and source checks',html)
        self.assertNotIn('Preview simulated results',html)
        claim = dict(id='1'*64,kind='behavior',line=36,text='A test result.',cited=True)
        html = render(entry(1,claims=[claim],integration='openssh'))
        self.assertIn('>Local integration test</span>',html)
        self.assertNotIn('>Simulated test</span>',html)
