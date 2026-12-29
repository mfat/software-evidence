"""Exercise a separate publication without executing either fixture."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, core, onboarding, project_answer, project_identity as identity, project_site
from tests.test_replay_onboarding import TrialRecords


class OnboardingSite(TrialRecords):
    def setUp(self):
        super().setUp()
        self.site = project_site.render(self.reports, tests=self.results, collection=onboarding.NAME,
                                        observations=self.selected)
        self.tmp = Path(self.enterContext(TemporaryDirectory()))

    def test_reconstruct_publication_with_a_separate_manifest_and_workflow_attempt(self):
        root = self.tmp / 'public'
        with patch.object(behavior, 'execute', side_effect=AssertionError('Unexpected worker')):
            digest = core.build(root, *core.load(), onboarding_site=self.site)
            core.verify(root, digest)
            files = core._read_tree(root)
            catalog = core.decode(files['catalog.json'])
            self.assertEqual(catalog['onboarding']['order'], sorted(self.pins))
            self.assertIn(b'href="onboarding/index.html"', files['index.html'])
            self.assertEqual({k.removeprefix('onboarding/'): v for k, v in files.items()
                              if k.startswith('onboarding/')}, self.site)
            expected = core.sha(self.site['SHA256SUMS'])
            onboarding.verify_publication(files, catalog, self.where, expected)
            for origin, pin in [(self.where, '0'*64), (dict(self.where, attempt=1), expected)]:
                with self.assertRaises(ValueError):
                    onboarding.verify_publication(files, catalog, origin, pin)

    def test_reject_extra_content_swapped_report_missing_pair_or_wrong_recipe(self):
        for site in ({**self.site, 'other/trust.md': b'demo'},
                     {**self.site, 'reader/report.json': self.site['native/report.json']},
                     project_site.render(self.reports, collection='onboarding', observations=self.selected),
                     project_site.render(self.reports, tests=self.results, observations=self.selected)):
            with self.assertRaises(ValueError):
                onboarding.publish({}, site)
        for changed in ({}, dict(self.selected, native=self.selected['reader']),
                        dict(self.selected, native='a'*64)):
            with self.assertRaises(ValueError):
                project_site.render(self.reports, observations=changed)

    def test_recipes_bind_the_reviewed_files_and_answer_replay(self):
        registry = b'--registry data/onboarding/projects'
        both = registry + b' --plans data/onboarding/behavior'
        for key, call in self.selected.items():
            self.assertIn(f'{key}/index.html#{call}'.encode(), self.site['index.html'])
            self.assertIn(registry, self.site[key + '/index.html'])
        self.assertIn(both, self.site['reader/behavior.html'])
        answer, = project_answer.records(self.results['reader'], collection='onboarding')
        stem = 'reader/answer-' + answer['id']
        self.assertIn(both, self.site[stem + '.html'])
        self.assertNotIn(b'--registry DIR', self.site[stem + '.html'])
        self.assertIn(b'Keep the registry and plan paths', self.site[stem + '.html'])
        path = self.tmp / 'answer.json'
        path.write_bytes(self.site[stem + '.json'])
        args = path, answer['id'], self.pins['reader'], self.plan, self.tmp
        execution = dict(plan_sha256=core.sha(core.encode(self.plan)), states=['PP'])
        with patch.object(identity, 'checkout', return_value=self.where['revision']), \
                patch.object(behavior, 'execute', return_value=execution) as worker:
            with self.assertRaises(ValueError):
                project_answer.verify(*args, collection='other')
            worker.assert_not_called()
            self.assertEqual(project_answer.verify(*args, collection='onboarding')['replayed_cases'], 2)
            worker.assert_called_once()


class TrialConfiguration(TestCase):
    def test_frozen_registration_and_explicit_trusted_paths(self):
        registrations, plans, selected = onboarding.inputs()
        self.assertEqual(list(registrations), ['pip', 'redis'])
        self.assertEqual(selected.keys(), registrations.keys())
        self.assertEqual(list(plans), ['pip'])
        root = onboarding.ROOT
        self.assertEqual(identity.collection_name(root / 'projects', root / 'behavior'), 'onboarding')
        self.assertIsNone(identity.collection_name(root / 'projects', core.DATA / 'behavior'))
        for name in ('../demo', 'foo --git other', 'foo/bar', ''):
            with self.assertRaises(ValueError):
                identity.replay_options(name)

    def test_read_only_workers_and_post_deploy_checkout(self):
        workflow = (core.BASE / '.github/workflows/pages.yml').read_text()
        self.assertEqual(workflow.count('behavior actions --registry data/onboarding/projects '
                                        '--plans data/onboarding/behavior'), 2)
        build = workflow.split('\n  build:\n')[1].split('\n  deploy:\n')[0]
        for field in ('behavior', 'behavior-replay'):
            self.assertEqual(build.count('needs.' + field + '.outputs.onboarding'), 2)
        self.assertLess(build.index('sha256sum "$RUNNER_TEMP/onboarding/SHA256SUMS"'),
                        build.index('actions/upload-pages-artifact@'))
        job = workflow.split('\n  replay-onboarding:\n')[1].split('\n  replay-answers:\n')[0]
        for field in ('needs: [build, deploy, verify-live]', 'contents: read', 'persist-credentials: false',
                      'ref: ${{ github.sha }}', 'EXPECTED: ${{ needs.build.outputs.onboarding }}',
                      'python3 -B -S -m tools.replay_onboarding'):
            self.assertIn(field, job)
        self.assertNotRegex(job, r'write|token|secrets|continue-on-error|always\(')
