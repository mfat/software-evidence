"""Check the drill as a reader with no JavaScript or assumed site root."""
from unittest import TestCase

from portal import recovery_page, shell
from portal.core import decode, encode
from tests.test_release_page import Reader


def sample():
    origin = dict(repo='example/evidence', revision='9'*40, run=45, attempt=2)
    cases = ('provider_unavailable', 'tag_moved', 'worker_disagreement')
    failures = [dict(case=k, check='Stopped.', rejected=True, control_passed=True) for k in cases]
    source = dict(manifest_sha256='a'*64, file_count=12, checked_at='2026-12-28T10:00:01+00:00',
                  failed_at='2026-12-28T10:00:02+00:00', restored_at='2026-12-28T10:00:03+00:00',
                  changed_file='index.html', original_sha256='b'*64, altered_sha256='c'*64,
                  restored_sha256='b'*64, restored_manifest_sha256='a'*64, status='unknown', restored=True)
    behavior = dict(source, file_count=19, manifest_sha256='d'*64, restored_manifest_sha256='d'*64)
    return dict(origin=origin, failures=failures, sites=dict(source=source, behavior=behavior))


class RecoveryPage(TestCase):
    def test_shows_dates_in_sequence_and_distinguishes_drill_from_public_check(self):
        report = sample()
        raw = recovery_page.render(report)
        self.assertEqual(raw, recovery_page.render(decode(encode(report))))
        page = Reader(raw)
        self.assertNotIn('script', page.tags)
        self.assertIn("default-src 'none'", raw.decode())
        self.assertEqual(set(page.links) - shell.links('../'), {'report.json', 'source/index.html',
                         'behavior/index.html', 'source/SHA256SUMS', 'behavior/SHA256SUMS',
                         'https://github.com/example/evidence/actions/runs/45/attempts/2'})
        self.assertIn('../index.html', page.links)
        self.assertEqual(page.dates, [s[k] for s in report['sites'].values()
                                     for k in ('checked_at', 'failed_at', 'restored_at')])
        for phrase in ('Controlled drill', 'Last successful check', 'Unknown at failure',
                       '12 files matched', '19 files matched', 'Behavior workflow only',
                       'python3 -B -S -m portal.deployed --base URL --expected HASH'):
            self.assertIn(phrase, page.text)
        for digest in 'abcd':
            self.assertIn(digest * 64, page.text)

    def test_local_run_has_no_external_links_or_active_inputs(self):
        report = sample()
        report['origin'] = None
        report['failures'][1]['check'] = '<img src="secret"><script>alert(1)</script>'
        page = Reader(recovery_page.render(report))
        self.assertIn('Local rehearsal', page.text)
        self.assertFalse({'img', 'script'} & set(page.tags))
        self.assertFalse(any('://' in link for link in page.links))

    def test_conflicting_inputs_never_display_as_a_recovery(self):
        for field, invalid in (('failed_at', '2026-12-28T09:00:00+00:00'), ('status', 'current'),
                               ('restored_sha256', 'f'*64), ('altered_sha256', 'b'*64),
                               ('restored_manifest_sha256', 'f'*64), ('restored', False),
                               ('altered_sha256', '<img src=x>'), ('file_count', True)):
            report = sample()
            report['sites']['behavior'][field] = invalid
            with self.subTest(field=field), self.assertRaises(ValueError):
                recovery_page.render(report)
        for key in ('control_passed', 'rejected'):
            report = sample()
            report['failures'][0][key] = False
            with self.assertRaises(ValueError):
                recovery_page.render(report)
        report = sample()
        report['origin']['repo'] = 'owner/"><script>'
        with self.assertRaises(ValueError):
            recovery_page.render(report)
