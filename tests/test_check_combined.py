"""Exercise the post-publication check with synthetic in-memory HTTP responses."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from portal import core, deployed
from tests.test_deployed import BASE, response
from tools import check_combined as combined


class CombinedCheck(TestCase):
    def setUp(self):
        self.data = {'.nojekyll': b'', 'index.html': b'home', 'catalog.json': b'{}'}
        for prefix in ('onboarding/', 'recovery/source/', 'recovery/behavior/'):
            self.data[prefix + '.nojekyll'] = b''
            self.data[prefix + 'SHA256SUMS'] = b'public inventory'
        self.data['releases/archive.json'] = b'older record'
        self.data['SHA256SUMS'] = core.inventory(self.data)
        self.pin = core.sha(self.data['SHA256SUMS'])
        self.args = ['--base', BASE, '--expected', self.pin, '--refresh', '42-1']
        self.public = {k for k in self.data if not k.endswith('.nojekyll')}
        self.get = self.enterContext(patch.object(combined, 'build_opener')).return_value.open
        self.get.side_effect = self.serve
        self.wait = self.enterContext(patch.object(combined, 'sleep'))

    def serve(self, url, timeout):
        return response(url, self.data[url.removeprefix(BASE).split('?')[0]])

    def test_all_public_files_including_nested_manifests_and_archive(self):
        output = StringIO()
        with redirect_stdout(output):
            combined.main(self.args)
        self.assertTrue(output.getvalue().startswith('COMBINED '))
        self.assertEqual(core.decode(output.getvalue()[9:].encode()),
                         dict(manifest_sha256=self.pin, public_files=len(self.public)))
        self.assertCountEqual([c.args[0] for c in self.get.call_args_list],
                              [BASE + name + '?run=42-1-1' for name in self.public])

    def test_unsafe_paths_or_changed_markers_never_become_requests(self):
        original = self.data['SHA256SUMS']
        cases = [original + original, original.split(b'\n', 1)[1], original.rstrip()]
        for path in ('../record', 'private/.nojekyll', 'onboarding/.nojekyll',
                     'onboarding/.hidden', 'recovery/source', 'index.html/sub'):
            cases.append(core.inventory({**self.data, path: b'changed'}))
        for raw in cases:
            self.data['SHA256SUMS'] = raw
            with self.assertRaises(ValueError):
                combined.verify(BASE, core.sha(raw), '42', attempts=1)
        with self.assertRaises(ValueError):
            combined.verify(BASE, self.pin, '42', attempts=1)
        self.assertEqual({c.args[0] for c in self.get.call_args_list}, {BASE + 'SHA256SUMS?run=42-1'})

    def test_retry_requires_a_complete_new_pass_and_never_echoes_a_failed_response(self):
        self.data['releases/archive.json'] = b'PrivateRehearsalMarker'
        log = StringIO()
        with redirect_stdout(log), redirect_stderr(log), self.assertRaises(SystemExit) as caught:
            combined.main(self.args)
        self.assertFalse(log.getvalue())
        self.assertEqual(str(caught.exception), 'Combined publication check failed.')
        self.assertEqual([call.args[0] for call in self.wait.call_args_list], [10, 20, 30, 40, 50])
        for n in range(1, 7):
            self.assertIn(BASE + f'SHA256SUMS?run=42-1-{n}', [c.args[0] for c in self.get.call_args_list])

    def test_a_late_publication_requires_one_complete_pass_after_stale_files(self):
        def serve(url, timeout):
            if 'releases/archive.json?' in url and not url.endswith('-6'):
                return response(url, b'previous publication')
            return self.serve(url, timeout)

        self.get.side_effect = serve
        result = combined.verify(BASE, self.pin, '42-1-combined')
        self.assertEqual(result, dict(manifest_sha256=self.pin, public_files=len(self.public)))
        self.assertEqual(self.wait.call_count, 5)
        last = [c.args[0] for c in self.get.call_args_list if c.args[0].endswith('-6')]
        self.assertCountEqual(last, [BASE + name + '?run=42-1-combined-6' for name in self.public])

    def test_reject_untrusted_locations_redirects_and_excess_bytes(self):
        for base, refresh in [(BASE + '../', '42'), (BASE, '42&extra')]:
            with self.assertRaises(ValueError):
                combined.verify(base, self.pin, refresh)
        self.get.assert_not_called()
        with patch.object(combined, 'MAX_SITE', 10), self.assertRaisesRegex(ValueError, 'too large'):
            combined.verify(BASE, self.pin, '42')
        with patch.object(deployed, 'MAX_FILE', 4), self.assertRaisesRegex(ValueError, 'Oversized'):
            combined.verify(BASE, self.pin, '42')
        self.get.side_effect = HTTPError(BASE, 302, 'Moved', {}, None)
        with self.assertRaisesRegex(ValueError, 'redirect'):
            combined.verify(BASE, self.pin, '42')
        self.wait.assert_not_called()
