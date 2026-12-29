"""Check the generator license and reviewed third-party files in a clean checkout, without network access."""
from hashlib import sha256
from pathlib import Path
from unittest import TestCase

from portal import core, trust


ROOT = Path(__file__).resolve().parents[1]
# Neuronautix/TRUST.md at 354beab9732bc72e357507c3a3f4b2f67b3cfced.
REFERENCE = {
    'CITATION.cff': '90be48a472ede6a09d6053fe2d934860abff90745781e1cce82ff5ab7fcc50f6',
    'LICENSE': '7ccd54561da761e6dca664383efce882ce9697e73448a25e8f90466f8db9ce43',
    'schema/trust.schema.json': '49620eb0bb3a96c1462fcb6759ae5cb54dd6490a7db9b5cdccb6bbfe1acf83bf',
    'schema/v0.1/trust.schema.json': '4d50bd581bd0836b3d5b1f14b114e5d0e5003b4499e3b499f6c110b8ae75152a',
    'schema/v0.2/trust.schema.json': '03105d663622789038fba8de359eeba7b263aae70f36985bef357448ca40ff85',
    'schema/v0.3/trust.schema.json': '29b5e49e746b89124b32b42ca4aee95d92cb5b5d73ada9e7e0c2284ca9573acf',
    'schema/v0.4/trust.schema.json': '49620eb0bb3a96c1462fcb6759ae5cb54dd6490a7db9b5cdccb6bbfe1acf83bf',
    'tools/validate.py': '8bc6deff6c284e4af7eac8a5529caaa2085a7c67982efebe6d5ba5615783c3af',
}
BUNDLED_GPL = 'e0dd489255e9384897c34e5fe9b05e611035542b39e927c0c3e0ed9a3bbde8b7'
UPSTREAM_GPL = '230184f60bae2feaf244f10a8bac053c8ff33a183bcc365b4d8b876d2b7f4809'


class DistributionNotices(TestCase):
    def test_original_generator_license_matches_the_recorded_decision(self):
        decision = core.read(ROOT / 'evidence/milestone-5a.json')['distribution']
        self.assertEqual(decision['generator_license'], 'MIT')
        self.assertEqual(decision['license_path'], 'LICENSE')
        license_file = ROOT / 'LICENSE'
        self.assertFalse(license_file.is_symlink())
        raw = license_file.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), decision['license_sha256'])
        self.assertEqual(raw.decode('utf-8').splitlines()[:3], [
            'MIT License', '', 'Copyright (c) 2026 ' + decision['copyright_holder']])

    def test_original_validator_schemas_license_and_citation(self):
        folder = ROOT / 'vendor/trust-md'
        for name, digest in REFERENCE.items():
            with self.subTest(name=name):
                path = folder / name
                self.assertFalse(path.is_symlink())
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), digest)
        self.assertEqual(trust.ROOT, folder)
        for name in ('tools/validate.py', 'schema/v0.4/trust.schema.json'):
            self.assertEqual(trust.PINS[name], REFERENCE[name])

    def test_excerpts_keep_license_texts_in_both_site_copies(self):
        files = core.compile_files(*core.load(), no_trust=True)
        for project in ('sshpilot', 'flickterm'):
            with self.subTest(project=project):
                name = f'licenses/{project}.txt'
                raw = (ROOT / name).read_bytes()
                self.assertEqual(sha256(raw).hexdigest(), BUNDLED_GPL)
                # Only the very last LF differs from the original upstream CRLF.
                self.assertEqual(sha256(raw[:-1] + b'\r\n').hexdigest(), UPSTREAM_GPL)
                self.assertEqual(files[name], raw)
                self.assertEqual((ROOT / 'docs' / name).read_bytes(), raw)
                for manifest in (files['SHA256SUMS'], (ROOT / 'docs/SHA256SUMS').read_bytes()):
                    self.assertIn(f'{BUNDLED_GPL}  {name}'.encode(), manifest.splitlines())

    def test_notice_index_covers_all_curated_release_sources(self):
        notices = (ROOT / 'THIRD-PARTY.md').read_text(encoding='utf-8')
        for path in ('vendor/trust-md/LICENSE', 'vendor/trust-md/CITATION.cff',
                     'licenses/sshpilot.txt', 'licenses/flickterm.txt'):
            self.assertIn(f'({path})', notices)
        releases = list(core.read(core.DATA / 'records.json')['projects'].values())
        releases.extend(core.read(path)['index'] for path in (core.DATA / 'archive').glob('*.json'))
        for release in releases:
            self.assertIn(f"https://github.com/{release['repo']}/blob/{release['commit']}/", notices)
