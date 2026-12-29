"""Rehearse publication failure and recovery with real HTTP and synthetic records."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, deployed, project_site, recovery, recovery_site
from portal.core import read, sha
from tests.test_release_history import documents
from tools import recovery_drill as drill


class RecoveryDrill(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source, self.measured, self.out = root / 'source', root / 'behavior', root / 'drill.json'
        data = documents('v1', 'a' * 40)
        self.reports, self.results = {'sample': data['report']}, {'sample': data['result']}
        self.origin = data['report']['origin']
        project_site.save(self.source, self.reports)
        project_site.save(self.measured, self.reports, self.results)
        self.args = ['--source', str(self.source), '--behavior', str(self.measured), '--out', str(self.out)]
        self.enterContext(patch.object(behavior, 'execute', side_effect=AssertionError('Executed project')))

    def test_cli_recovers_both_sites_at_same_addresses_without_editing_inputs(self):
        before = {p: p.read_bytes() for p in self.source.parent.rglob('*') if p.is_file()}
        with patch.object(deployed, 'verify', wraps=deployed.verify) as verify, redirect_stdout(StringIO()):
            drill.main(self.args)
        report = read(self.out)
        self.assertEqual(report['schema'], recovery_site.SCHEMA)
        self.assertIsNone(report['origin'])
        self.assertEqual([r['case'] for r in report['failures']], list(recovery_site.CASES))
        self.assertNotIn(b'127.0.0.1', self.out.read_bytes())
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        for site in (self.source, self.measured):
            row = report['sites'][site.name]
            pin = sha(before[site / 'SHA256SUMS'])
            calls = [c for c in verify.call_args_list if c.args[1] == pin]
            self.assertEqual(len(calls), 4)
            self.assertEqual(len({c.args[0] for c in calls}), 1)
            self.assertTrue(calls[0].args[0].startswith('http://127.0.0.1:'))
            self.assertEqual(row['restored_manifest_sha256'], pin)
            self.assertEqual(row['restored_sha256'], sha(before[site / 'index.html']))
            self.assertEqual(row['altered_sha256'], sha(recovery_site.ALTERED))
            self.assertEqual(row['status'], 'unknown')
            project_site.read_site(site)

    def test_actions_binds_drill_to_the_generator_checkout_and_both_sites(self):
        with patch.object(drill.identity, 'origin', return_value=self.origin), \
             patch.object(drill.identity, 'checkout', return_value=self.origin['revision']):
            report = drill.run(self.source, self.measured, actions=True)
        recovery_site.publish({}, (self.reports, report), self.reports, self.results)
        with patch.object(drill.identity, 'origin', return_value=dict(self.origin, run=46)), \
             patch.object(drill.identity, 'checkout', return_value=self.origin['revision']), \
             self.assertRaisesRegex(ValueError, 'origin'):
            drill.main(self.args + ['--actions'])
        self.assertFalse(self.out.exists())

    def test_workflow_modes_release_pins_and_origins_must_match(self):
        with self.assertRaisesRegex(ValueError, 'source-only'):
            drill.run(self.measured, self.source)
        other = documents('v2', 'b' * 40)
        project_site.save(self.source, {'sample': other['report']})
        with self.assertRaisesRegex(ValueError, 'identities'):
            drill.main(self.args)
        self.reports['sample']['origin'] = dict(self.origin, run=99)
        project_site.save(self.source, self.reports)
        with self.assertRaisesRegex(ValueError, 'origin'):
            drill.main(self.args)
        self.assertFalse(self.out.exists())

    def test_no_credit_for_wrong_failure_or_acceptance_of_corrupt_index(self):
        verify = deployed.verify
        for value, error in [(None, 'accepted'), (ValueError('transport unavailable'), 'unavailable')]:
            def faulty(*args, keep=None):
                if keep and keep.name == 'rejected':
                    if value:
                        raise value
                    return
                return verify(*args, keep=keep)

            with self.subTest(error=error), patch.object(deployed, 'verify', faulty), \
                 self.assertRaisesRegex(ValueError, error):
                drill.main(self.args)
            self.assertFalse(self.out.exists())

    def test_rechecks_non_index_bytes_after_restore(self):
        restore = recovery.restore

        def incomplete(artifact, pin, out):
            receipt = restore(artifact, pin, out)
            (out / 'sample/report.json').write_bytes(b'{}')
            return receipt

        with patch.object(recovery, 'restore', incomplete), \
             self.assertRaisesRegex(ValueError, 'hash mismatch: sample/report.json'):
            drill.main(self.args)
        self.assertFalse(self.out.exists())

    def test_never_write_into_input_site_or_replace_an_existing_report(self):
        self.out.write_bytes(b'old')
        for target in (self.out, self.measured / 'drill.json'):
            with self.subTest(target=target), self.assertRaises(ValueError):
                drill.main([*self.args[:-1], str(target)])
        self.assertEqual(self.out.read_bytes(), b'old')
        self.assertFalse((self.measured / 'drill.json').exists())

    def test_combined_site_reproduces_both_inventories_and_rejects_rehashed_edits(self):
        from portal import core
        site = self.out.parent / 'combined'
        report = drill.run(self.source, self.measured)
        core.build(site, *core.load(), repositories=self.reports, behavior_tests=self.results,
                   recovery_data=(self.reports, report))
        core.verify(site)
        catalog = read(site / 'catalog.json')['recovery']
        self.assertIn(b'recovery/index.html', (site / 'index.html').read_bytes())
        for key, original in [('source', self.source), ('behavior', self.measured)]:
            self.assertEqual(catalog['manifests'][key], sha((original / 'SHA256SUMS').read_bytes()))
            self.assertEqual(core._read_tree(original, project_site.FORMAT),
                             core._read_tree(site / 'recovery' / key, project_site.FORMAT))
        files = core._read_tree(site)
        for key in ('source', 'behavior'):
            row = report['sites'][key]
            for change in (dict(file_count=1), dict(altered_sha256='c'*64),
                           dict(manifest_sha256='f'*64, restored_manifest_sha256='f'*64)):
                modified = dict(report, sites={**report['sites'], key: {**row, **change}})
                files['recovery/report.json'] = core.encode(modified)
                files['SHA256SUMS'] = core.inventory(files)
                core.write_tree(site, files, core.FORMAT)
                with self.subTest(key=key, change=change), self.assertRaisesRegex(ValueError, 'standalone site'):
                    core.verify(site)
