"""Generated tests only use reviewed inputs. Publication binds every result to the release."""
from copy import deepcopy
from pathlib import Path
from subprocess import TimeoutExpired
from unittest import TestCase
from unittest.mock import patch

from portal import agent_behavior, agent_protocol, case_plans, matrix
from portal.core import BASE, decode, encode, sha
from tests.test_agent import fixture


class CasePlans(TestCase):
    def test_pinned_domains_and_driver_bytes(self):
        plans = case_plans.load_plans()
        expected = dict(registry=12, bitwarden=10, website=9, rescan=4,
                        master=16, password=12, framing=8, keyring=8, filelink=12, guard=16, startup=9,
                        passrun=16, bwrun=16, rbwrun=16, addin=8, shutdown=8, reset=16, pause=16,
                        attach=12, pluginlist=12,
                        effective=8, diagnostics=8, editor=12, tcpconnect=4, tcpwrite=6, unixconnect=6,
                        tcpread=8, unixprepare=8, unixowner=6, unixsweep=8,
                        guardbegin=8, guardend=8, shortcutbus=12)
        self.assertEqual({n:len(case_plans.inputs(s)) for n,s in plans.items()},expected)
        for spec in plans.values():
            self.assertEqual(sha((BASE/spec['driver']).read_bytes()),spec['driver_sha256'])
            choices = case_plans.inputs(spec)
            self.assertEqual(len(set(choices)),len(choices))
            self.assertEqual(choices[0],(0,)*len(spec['axes']))
            self.assertEqual(choices[-1],tuple(len(a['values'])-1 for a in spec['axes']))
        altered = deepcopy(plans)
        altered['registry']['axes'][0]['values'].reverse()
        with patch.object(case_plans,'read',return_value=altered), self.assertRaises(ValueError):
            case_plans.load_plans()

    def test_reject_oversized_or_incomplete_domains_and_raw_arguments(self):
        for sizes in [(), (2,), (1,2), (2,0), (2,2,2,2), (2,10), (3,3,2)]:
            with self.subTest(sizes=sizes), self.assertRaises(ValueError):
                case_plans.inputs(dict(axes=[dict(values=list(range(n))) for n in sizes]))
        with patch.object(agent_behavior,'TemporaryDirectory') as directory:
            for indices in [[1,0], ('0',1), (0,True), (0,-1), (9,0), (1,0,1,0)]:
                with self.subTest(indices=indices), self.assertRaises(ValueError):
                    agent_behavior._exercise({},b'',b'',indices)
            directory.assert_not_called()

    def test_shared_driver_cannot_mix_plugin_targets_or_claims(self):
        first, second = [case_plans.PLANS[k] for k in ('reset','pause')]
        self.assertEqual(first['driver_sha256'],second['driver_sha256'])
        self.assertEqual(case_plans.compile_flags(first),['-DEVIDENCE_TARGET=3'])
        for edit in [dict(target=4), dict(target=True), dict(target='3'), dict(family='other'),
                     dict(record='c'*64), dict(lines=[1,2]), dict(driver_sha256='0'*64)]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                case_plans.compile_flags(dict(first, **edit))
        result = dict(outcome='pass',drivers={first['driver']:first['driver_sha256']})
        wrong = dict(agent_behavior.ADAPTERS[first['record']]['record'],id=second['record'])
        self.assertEqual(agent_protocol.observations(dict(record=wrong,reviewed_behavior=result))['observed'],[])

    def test_missing_or_disagreeing_daily_result_blocks_the_build(self):
        outcomes = dict.fromkeys(agent_behavior.ADAPTERS,'pass')
        one = next(iter(outcomes))
        first = matrix.receipt({}, {}, outcomes)
        outcomes[one] = 'fail'
        second = matrix.receipt({}, {}, outcomes)
        with self.assertRaises(ValueError):
            matrix.agree(first,sha(encode(second)))
        del outcomes[one]
        with self.assertRaises(ValueError):
            matrix.receipt({}, {}, outcomes)

    def test_daily_checks_preserve_old_drivers_and_require_exact_new_digests(self):
        plans = case_plans.PLANS
        daily = dict(case_plans.daily_drivers())
        self.assertEqual(set(daily),{plans[n]['record'] for n in set(plans)-{'registry','website'}})
        for key in ('registry','website'):
            old = agent_behavior.ADAPTERS[plans[key]['record']]
            self.assertNotEqual(old['driver'],plans[key]['driver'])
        for ident,adapter in daily.items():
            for outcome, digest, expected in [('pass',adapter['driver_sha256'],adapter['facts']),
                                             ('fail',adapter['driver_sha256'],[]), ('pass','0'*64,[])]:
                result = dict(outcome=outcome,drivers={adapter['driver']:digest})
                self.assertEqual(agent_protocol.observations(dict(record=dict(adapter['record'],id=ident),reviewed_behavior=result))['observed'],expected)


class MatrixExecution(TestCase):
    def setUp(self):
        row, files = fixture()
        self.spec = dict(case_plans.PLANS['bitwarden'],record=row['id'],filesha256=sha(files[0][2]),
                         lines=[1,2], axes=[dict(values=['A','B']),dict(values=['C','D'])],
                         **{k:row[k] for k in ('path','commit','line','blob')})
        self.enterContext(patch.object(case_plans,'PLANS',{'sample':self.spec}))
        self.enterContext(patch.object(matrix,'source_files',return_value=files))
        self.exercise = self.enterContext(patch.object(agent_behavior,'_exercise'))
        self.enterContext(patch('builtins.print'))

    def test_wrong_release_file_line_call_or_program_stops_before_execution(self):
        for field, value in [('commit','d'*40), ('filesha256','d'*64), ('blob','d'*40),
                             ('record','d'*64), ('lines',[1,1]), ('lines',[1,3]),
                             ('driver_sha256','d'*64), ('driver','probes/matrix_registry.py')]:
            with self.subTest(field=field), patch.dict(self.spec,{field:value}), self.assertRaises(ValueError):
                matrix.cases('sshpilot',Path('fixture'))
        self.exercise.assert_not_called()

    def test_opposite_execution_orders_preserve_failures_and_timeouts(self):
        def exercise(spec, raw, driver, indices):
            if indices == (1,0):
                raise TimeoutExpired('fixture', 1)
            return 'fail' if indices == (0,1) else 'pass'

        self.exercise.side_effect = exercise
        for reverse in (False,True):
            self.exercise.reset_mock()
            result = matrix.cases('sshpilot',Path('fixture'),reverse=reverse)
            expected = [(0,0),(0,1),(1,0),(1,1)]
            self.assertEqual([c.args[-1] for c in self.exercise.call_args_list],
                             expected[::-1] if reverse else expected)
            self.assertEqual(result,{'sample':['pass','fail','error','pass']})


class MatrixPublication(TestCase):
    def setUp(self):
        self.origin = dict(repo='mfat/software-evidence',revision='a'*40,run=10,attempt=2,job='probes')
        projects, results = {}, {}
        for name, spec in case_plans.PLANS.items():
            app = projects.setdefault(spec['project'],dict(tag=spec['tag'],release=dict(records=[])))
            row = {k:spec[k] for k in ('commit','project','path','blob','line')}
            app['release']['records'].append(dict(row,id=spec['record']))
            results[name] = ['pass'] * len(case_plans.inputs(spec))
        self.files = {'architecture/evidence.json':encode(dict(projects=projects))}
        self.first = matrix.receipt(self.origin,results,dict.fromkeys(agent_behavior.ADAPTERS,'pass'))

    def test_replay_disagreement_blocks_publication(self):
        digest = sha(encode(self.first))
        changed = deepcopy(self.first)
        changed['results']['bitwarden'][0] = 'error'
        for other in [changed, dict(self.first,origin=dict(self.origin,attempt=3)),
                      dict(self.first,plan_sha256='0'*64), dict(self.first,programs={})]:
            with self.assertRaises(ValueError):
                matrix.agree(other,digest)

    def test_incomplete_or_malformed_results_rejected(self):
        for edit in [dict(registry=[]),dict(website=['pass']*10),dict(rescan=['pass']*3+['skip']),
                     dict(bitwarden='pass'),dict(extra=['pass'])]:
            receipt = dict(self.first,results=dict(self.first['results'],**edit))
            with self.assertRaises(ValueError):
                matrix.publish(self.files,receipt,self.origin)
        for receipt in [dict(self.first,results={}),dict(self.first,programs={}),
                        dict(self.first,origin=dict(self.origin,attempt=3)),dict(self.first,plan_sha256='f'*64)]:
            with self.assertRaises(ValueError):
                matrix.publish(self.files,receipt,self.origin)
        self.assertNotIn(matrix.PATH,self.files)

    def test_aggregate_and_per_input_integration_checks_must_agree(self):
        for daily, single in [('fail','pass'), ('pass','error')]:
            first = deepcopy(self.first)
            first['results']['shortcutbus'][0] = single
            first['daily'][case_plans.PLANS['shortcutbus']['record']]['outcome'] = daily
            with self.assertRaisesRegex(ValueError,'Integration suite disagrees'):
                matrix.publish(self.files,first,self.origin)
            self.assertNotIn(matrix.PATH,self.files)

    def test_mismatched_release_record_rejected(self):
        evidence = decode(self.files['architecture/evidence.json'])
        evidence['projects']['flickterm']['release']['records'][0]['blob'] = 'b'*40
        self.files['architecture/evidence.json'] = encode(evidence)
        with self.assertRaises(ValueError):
            matrix.publish(self.files,self.first,self.origin)
        self.assertNotIn(matrix.PAGE,self.files)

    def test_agreed_results_publish_all_inputs_and_only_confirmed_facts(self):
        self.first['results']['website'][0] = 'fail'
        self.first['results']['bitwarden'][-1] = 'error'
        accepted = matrix.agree(self.first,sha(encode(self.first)))
        ref = matrix.publish(self.files,accepted,self.origin)
        self.assertEqual(sha(self.files[ref['path']]),ref['sha256'])
        self.assertEqual(sha(self.files[ref['page']]),ref['page_sha256'])
        report = decode(self.files[matrix.PATH])
        self.assertEqual(report['execution'],accepted)
        self.assertEqual(report['jobs'],['probes','regenerate'])
        for name,suite in report['suites'].items():
            spec = case_plans.PLANS[name]
            self.assertEqual([tuple(c['inputs']) for c in suite['cases']],case_plans.inputs(spec))
            self.assertEqual([c['outcome'] for c in suite['cases']],accepted['results'][name])
            self.assertTrue(spec['facts'])
            self.assertEqual(suite['facts'],[] if name in ('website','bitwarden') else spec['facts'])
