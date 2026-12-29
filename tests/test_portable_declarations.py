"""Public report declarations require a separate, independently supplied publisher."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless

from portal import core, deployed, project_site, trust
from tests.test_replay_onboarding import TrialRecords
from tests.test_trust import profile


@skipUnless(find_spec('yaml') and find_spec('jsonschema'), 'Optional validator dependencies unavailable')
class PortableDeclarations(TrialRecords):
    def setUp(self):
        super().setUp()
        self.site = Path(self.enterContext(TemporaryDirectory())) / 'site'
        self.profiles = {'reader': profile()}
        self.profiles['reader']['produced_by']['humans'][0]['name'] = 'Renée'
        self.profiles['reader']['produced_by']['agents'] = []

    def test_opt_in_is_per_project_and_leaves_scan_bytes_alone(self):
        import yaml
        plain = project_site.render(self.reports)
        self.assertFalse(any(name.endswith('trust.md') for name in plain))
        digest = project_site.save(self.site, self.reports, profiles=self.profiles)
        self.assertEqual(self.reports, project_site.read_site(self.site, self.pins,
                                                             profiles=self.profiles, expected=digest))
        files = core._read_tree(self.site, project_site.FORMAT)
        manifest = deployed.manifest(files['SHA256SUMS'], digest)
        self.assertEqual({k for k in files if k.endswith('trust.md')}, {'reader/trust.md'})
        for name in ('reader/report.json', 'reader/agent.json', 'native/index.html', 'native/report.json'):
            self.assertEqual(files[name], plain[name])
        self.assertIn(b'href="reader/trust.md"', files['index.html'])
        self.assertIn(b'href="trust.md"', files['reader/index.html'])
        self.assertNotIn(b'issues no TRUST.md', files['reader/index.html'])
        raw = files['reader/trust.md']
        row = core.decode(files['catalog.json'])['projects']['reader']['files']['trust.md']
        self.assertEqual(row, dict(path='reader/trust.md', sha256=core.sha(raw)))
        self.assertEqual(manifest['reader/trust.md'], row['sha256'])
        doc = yaml.safe_load(raw.split(b'---\n')[1])
        self.assertEqual(doc['license'], 'CC-BY-4.0')
        self.assertEqual(doc['produced_by'], self.profiles['reader']['produced_by'])
        self.assertEqual(doc['assessments'], [])
        self.assertEqual(doc['companions'], dict(claim_records='/web/site/reader/report.json'))
        self.assertEqual(doc['subjects'][0]['snapshot']['digest']['value'], core.sha(files['reader/report.json']))

    def test_require_both_trusted_inputs_and_the_exact_set_of_declarations(self):
        project_site.save(self.site, self.reports, profiles=self.profiles)
        for registry, profiles in [(None, self.profiles), (self.pins, None),
                                   (self.pins, {'reader': profile()}), (self.pins, {'native': profile()})]:
            with self.subTest(profiles=profiles), self.assertRaises(ValueError):
                project_site.read_site(self.site, registry, profiles=profiles)
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            project_site.read_site(self.site, self.pins, profiles=self.profiles, expected='a'*64)
        project_site.save(self.site, self.reports)
        with self.assertRaises(ValueError):
            project_site.read_site(self.site, self.pins, profiles=self.profiles)

    def test_no_inheritance_or_fallback_on_bad_profiles(self):
        for profiles in ({}, [], {'another': profile()}, {'native': None}, {'reader': {'license': 'MIT'}}):
            with self.subTest(profiles=profiles), self.assertRaises(ValueError):
                project_site.render(self.reports, profiles=profiles)
        with self.assertRaises(ValueError):
            project_site.render(self.reports, profiles=self.profiles, nested=True)

    def test_a_valid_declaration_can_still_describe_the_wrong_publisher_or_revision(self):
        report = core.encode(self.reports['reader'])
        project = self.pins['reader']
        publisher = self.profiles['reader']
        raw = trust.report_declaration(project, report, publisher)
        trust.check_declaration(raw)
        for data, expected in [(report, profile()), (core.encode(self.reports['native']), publisher),
                               (report + b' ', publisher), (report, dict(publisher, license='NOASSERTION')),
                               (report, dict(publisher, base_url='https://docs.our-domain.org/other'))]:
            with self.subTest(publisher=expected), self.assertRaises(ValueError):
                trust.check_report_declaration(raw, project, data, expected)
