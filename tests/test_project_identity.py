"""1B. A saved file, a digest, source and behavioral replay answer different questions."""
from datetime import datetime
import json
from unittest import TestCase
from unittest.mock import patch

from portal import core, projects
from tests import test_project_cli as fixtures


class SourceIdentity(TestCase):
    setUp=fixtures.Portable.setUp
    cli=fixtures.Portable.cli
    git=fixtures.Portable.git

    def test_report_and_fresh_checks_are_distinguishable(self):
        self.cli(*self.add,'--out',self.site)
        report=core.read(self.report)
        self.assertEqual(report['schema'],'software-evidence/project/2')
        self.assertEqual(report['observed_at'],report['snapshot']['checked_at'])
        self.assertIsNotNone(datetime.fromisoformat(report['observed_at']).tzinfo)
        self.assertIsNone(report['origin'])
        self.assertIsNone(report['generator']['revision'])
        for component in ('generator','scanner'):
            self.assertRegex(report[component]['sha256'],'^[0-9a-f]{64}$')
        self.assertEqual(report['scanner']['version'],'software-evidence/scanner/1')
        self.assertIn('/',report['environment']['platform'])
        self.assertRegex(report['environment']['python'],r'^\d+\.\d+$')
        self.assertEqual(report['verification'],dict(internal_consistency='match',
                         independent_digest='not_supplied',source_replay='not_run',
                         behavioral_replay='not_applicable',expectation='not_applicable'))
        args=['verify','--project','example-client','--report',self.report,'--git',self.clone]
        without=json.loads(self.cli(*args))
        self.assertEqual(without['verification'],dict(report['verification'],source_replay='match'))
        digest=core.sha(self.report.read_bytes())
        with_hash=json.loads(self.cli(*args,'--registry',self.registry,'--expected',digest))
        self.assertEqual(with_hash['verification'],dict(without['verification'],independent_digest='match'))
        for key in ('generator','origin','environment','observed_at','scanner','schema','scope'):
            self.assertEqual(with_hash[key],report[key])
        self.assertEqual(with_hash['pin'],report['project'])
        self.assertEqual(with_hash['registry'],'match')
        with patch.object(projects,'revision',side_effect=AssertionError):
            rejected=json.loads(self.cli(*args,'--expected','0'*64,fail=True))
        self.assertEqual(rejected['verification']['independent_digest'],'mismatch')
        self.assertEqual(rejected['verification']['source_replay'],'not_run')

    def test_hosted_origin_and_exact_environment_apply_to_every_source_record(self):
        self.cli(*self.add,'--out',self.site)
        saved=core.read(self.report)
        where=dict(repo='example/publisher',revision='a'*40,run=42,attempt=2)
        report=projects.collect(saved['project'],saved['snapshot'],self.clone,origin=where)
        self.assertEqual(report['generator']['revision'],where['revision'])
        self.report.write_bytes(core.encode(report))
        cmd=['verify','--project','example-client','--report',self.report,'--git',self.clone]
        from portal import project_identity as identity
        with patch.object(identity,'checkout',return_value=where['revision']):
            ok=json.loads(self.cli(*cmd,'--publication','example/publisher@42.2'))
            self.assertEqual(ok['verification']['source_replay'],'match')
            self.assertEqual(ok['origin'],where)
            self.cli(*cmd,'--publication','example/publisher@42.1',fail=True)
            with patch.object(identity,'source_environment',return_value=dict(platform='test/other',python='3.12')):
                wrong=json.loads(self.cli(*cmd,fail=True))
            self.assertEqual(wrong['verification']['source_replay'],'unavailable')
            self.assertEqual(wrong['verification']['internal_consistency'],'match')
        with patch.object(identity,'checkout',return_value='b'*40):
            self.cli(*cmd,fail=True)

    def test_standalone_publisher_keeps_the_actual_attempt_even_without_behavior(self):
        from portal import project_identity as identity
        self.cli(*self.add)
        where=dict(repo='example/guide',revision='b'*40,run=245,attempt=1)
        with patch.object(identity,'origin',return_value=where),\
                patch.object(identity,'checkout',return_value=where['revision']):
            self.cli('build','--registry',self.registry,'--actions','--out',self.site,
                     '--git','example-client='+str(self.clone))
            self.assertEqual(core.read(self.report)['origin'],where)
            cmd=['check','--registry',self.registry,'--site',self.site,'--actions']
            self.cli(*cmd)
            with patch.object(identity,'origin',return_value=dict(where,attempt=2)):
                self.cli(*cmd,fail=True)

    def test_changed_generator_or_scanner_cannot_be_verified_from_git_alone(self):
        self.cli(*self.add,'--out',self.site)
        saved=core.read(self.report)
        for key in ('generator','scanner'):
            changed=dict(saved)
            changed[key]=dict(saved[key],sha256='f'*64)
            self.report.write_bytes(core.encode(changed))
            with self.subTest(key=key),patch.object(projects,'revision',side_effect=AssertionError):
                verdict=json.loads(self.cli('verify','--project','example-client','--report',self.report,
                                            '--git',self.clone,'--expected',core.sha(self.report.read_bytes()),
                                            fail=True))
                self.assertEqual(verdict['verification']['independent_digest'],'match')
                self.assertEqual(verdict['verification']['internal_consistency'],'mismatch')
                self.assertEqual(verdict['verification']['source_replay'],'not_run')
