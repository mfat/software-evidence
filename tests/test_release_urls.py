"""URL checks must start with separately retained hashes and never discover remote targets."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal.core import encode, read, sha
from tools import check_release_urls as audit


BASE = 'https://example.org/project/trials/releases/'
NAMES = ('record.json', 'answer.json', 'plan.json', 'result.json', 'source.json',
         'request.json', 'reply.json', 'report.json')


def edition(ident, corrects=None):
    links = ['../../index.html', *NAMES, 'record.json']
    if corrects:
        links.append(f'../{corrects}/index.html')
    files = {name: encode(dict(file=name, revision=ident)) for name in NAMES}
    files['record.json'] = encode(dict(corrects=corrects))
    files['index.html'] = ''.join(f'<a href="{link}">Read</a>' for link in links).encode()
    return {f'versions/{ident}/{name}': raw for name, raw in files.items()}


class ReleaseURLs(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.first, self.second, self.correction = 'a' * 64, 'b' * 64, 'c' * 64
        self.raw = edition(self.first)
        self.a = self.manifest('a')
        self.raw.update(edition(self.second))
        self.b = self.manifest('b')
        self.raw.update(edition(self.correction, self.second))
        self.c = self.manifest('c')
        self.start = f'versions/{self.first}/'
        self.fetch = self.enterContext(patch.object(audit, 'build_opener')).return_value.open
        self.fetch.side_effect = self.serve
        self.enterContext(patch.object(audit, 'sleep'))

    def manifest(self, name, files=None):
        path = self.folder / name
        if files is None:
            files = {key: sha(raw) for key, raw in self.raw.items()}
        path.write_bytes(encode(dict(schema='software-evidence/release-manifest/1', files=files)))
        return path

    def serve(self, url, timeout):
        self.assertTrue(url.startswith(BASE))
        raw = self.raw[url[len(BASE):].split('?')[0]]
        response = BytesIO(raw)
        response.status = 200
        response.geturl = lambda: url
        return response

    def test_original_urls_deduplicated_after_upgrade_and_correction(self):
        result = audit.check(BASE, [self.a, self.b, self.c])
        self.assertEqual(result['manifests'], [sha(p.read_bytes()) for p in (self.a, self.b, self.c)])
        self.assertEqual(result['files'], read(self.c)['files'])
        self.assertEqual(result['base'], BASE)
        self.assertIsNone(result['refresh'])
        self.assertCountEqual([c.args[0] for c in self.fetch.call_args_list], [BASE + k for k in self.raw])
        self.assertEqual(audit.check(BASE, [self.a])['files'], read(self.a)['files'])

    def test_reject_malformed_urls_or_incomplete_manifests_before_fetch(self):
        for base in ('http://example.org/', BASE + '../', BASE + '?x=1', BASE + '#other',
                     'https://name:password@example.org/', BASE + '%0a/', BASE + '\\other/'):
            with self.subTest(base=base), self.assertRaises(ValueError):
                audit.check(base, [self.a])
        for key in ('../other.json', 'https://example.org/', self.start + 'data.js', self.start + 'plan.json?x',
                    self.start + 'a/../index.html', self.start.upper() + 'plan.json'):
            entries = dict(read(self.a)['files'])
            entries[key] = 'a' * 64
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.check(BASE, [self.a, self.manifest('bad', entries)])
        entries = read(self.b)['files']
        entries[self.start + 'plan.json'] = '0' * 64
        with self.assertRaises(ValueError):
            audit.check(BASE, [self.a, self.manifest('bad', entries)])
        entries.pop(self.start + 'plan.json')
        with self.assertRaises(ValueError):
            audit.check(BASE, [self.manifest('bad', entries)])
        with self.assertRaises(ValueError):
            audit.check(BASE, [self.a], 'x&param=other')
        with self.assertRaises(ValueError):
            audit.check(BASE, [self.manifest('bad', {})])
        self.a.write_bytes(self.a.read_bytes() + b' ')
        with self.assertRaises(ValueError):
            audit.check(BASE, [self.a])
        self.fetch.assert_not_called()

    def test_external_missing_or_wrong_links_rejected_even_if_rehashed(self):
        key = f'versions/{self.correction}/index.html'
        page = self.raw[key]
        for target in (b'//other.test/', b'https://other.test/record.json', b'../../extra',
                       b'answer.json', b'./plan.json#other', b'plan.json?query', b''):
            self.raw[key] = page.replace(b'plan.json', target)
            with self.subTest(target=target), self.assertRaises(ValueError):
                audit.check(BASE, [self.manifest('bad')])
        self.raw[key] = page.replace(self.second.encode(), self.first.encode())
        with self.assertRaises(ValueError):
            audit.check(BASE, [self.manifest('bad')])
        self.assertTrue(all(c.args[0] in {BASE + path for path in self.raw} for c in self.fetch.call_args_list))

    def test_changed_file_never_leaves_a_receipt(self):
        self.raw[self.start + 'plan.json'] += b'\n'
        out = self.folder / 'receipt'
        with self.assertRaises(ValueError):
            audit.main(['--base', BASE, '--manifest', str(self.a), '--out', str(out)])
        self.assertFalse(out.exists())
        self.assertEqual(sum(c.args[0].endswith('plan.json') for c in self.fetch.call_args_list), 3)

    def test_redirect_and_oversized_matching_content_fail(self):
        def redirect(url, timeout):
            response = self.serve(url, timeout)
            response.geturl = lambda: BASE + 'elsewhere'
            return response
        self.fetch.side_effect = redirect
        with self.assertRaises(ValueError):
            audit.check(BASE, [self.a])
        self.fetch.side_effect = self.serve
        with patch.object(audit, 'MAX_BYTES', 10), self.assertRaises(ValueError):
            audit.check(BASE, [self.a])

    def test_retry_and_exclusive_receipt(self):
        def stale(url, timeout):
            response = self.serve(url, timeout)
            if url.endswith('plan.json?run=101-1'):
                response = self.serve(url.replace('plan.json', 'source.json'), timeout)
                response.geturl = lambda: url
            return response
        self.fetch.side_effect = stale
        out = self.folder / 'receipt'
        args = ['--base', BASE, '--manifest', str(self.a), '--manifest', str(self.b),
                '--out', str(out), '--refresh', '101']
        with redirect_stdout(StringIO()):
            audit.main(args)
        self.assertEqual(read(out)['files'], read(self.b)['files'])
        self.assertEqual(read(out)['refresh'], '101')
        self.assertIn(BASE + self.start + 'plan.json?run=101-2', [c.args[0] for c in self.fetch.call_args_list])
        with self.assertRaises(FileExistsError):
            audit.main(args)
