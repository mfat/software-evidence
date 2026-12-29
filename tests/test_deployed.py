"""An independent manifest pin must precede any requests for deployed files."""
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch

from portal import deployed
from portal.core import inventory, read, sha
from portal.project_identity import timestamp

BASE = 'https://owner.github.io/evidence/nested/'
FILES = {'.nojekyll': b'', 'index.html': b'home', 'catalog.json': b'{}',
         'sample/report.json': b'{"version":1}', 'sample/behavior.html': b'test\n'}


class Deployed(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.keep = self.root / 'copy'
        self.out = self.root / 'check.json'
        self.data = dict(FILES, SHA256SUMS=inventory(FILES))
        self.pin = sha(self.data['SHA256SUMS'])

    def test_nested_http_drill_retains_only_verified_bytes_and_refuses_redirects(self):
        data, requests = dict(self.data), []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                raw = data[self.path.removeprefix('/repo/test/')]
                if raw is None:
                    self.send_response(302)
                    self.send_header('Location', '/repo/test/index.html')
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            base = f'http://127.0.0.1:{server.server_port}/repo/test'
            thread = Thread(target=server.serve_forever, args=(.02,), daemon=True)
            thread.start()
            try:
                args = ['--base', base, '--expected', self.pin, '--keep', str(self.keep),
                        '--out', str(self.out)]
                data['sample/behavior.html'] = None
                with self.assertRaisesRegex(ValueError, 'redirect'):
                    deployed.main(args)
                self.assertEqual(requests.count('/repo/test/index.html'), 1)
                self.assertFalse(list(self.root.iterdir()))
                data['sample/behavior.html'] = b'stale'
                with self.assertRaisesRegex(ValueError, 'mismatch'):
                    deployed.main(args)
                self.assertFalse(list(self.root.iterdir()))
                requests.clear()
                data.update(self.data)
                with redirect_stdout(StringIO()):
                    deployed.main(args)
            finally:
                server.shutdown()
                thread.join()
        receipt = read(self.out)
        self.assertEqual(receipt['schema'], deployed.SCHEMA)
        self.assertEqual(receipt['base'], base + '/')
        self.assertEqual(receipt['manifest_sha256'], self.pin)
        timestamp(receipt['checked_at'])
        self.assertEqual(receipt['files'], {k: sha(v) for k, v in data.items() if k != '.nojekyll'})
        self.assertCountEqual(requests, ['/repo/test/' + name for name in receipt['files']])
        self.assertEqual({p.relative_to(self.keep).as_posix(): p.read_bytes()
                          for p in self.keep.rglob('*') if p.is_file()}, data)

    def test_refuse_unsafe_inputs_and_existing_targets_before_network(self):
        self.keep.mkdir()
        alias = self.root / 'link'
        alias.symlink_to(self.keep)
        with patch.object(deployed, 'build_opener') as open_site:
            for bad in ('http://owner.github.io', 'http://localhost:8000/', 'http://127.0.0.1:70000/',
                        'https://user:secret@owner.github.io/', BASE + '../', BASE + 'x?key=1',
                        BASE + '%2e%2e/', BASE + '#file', BASE + 'path\n/', BASE + '/'):
                with self.subTest(base=bad), self.assertRaises(ValueError):
                    deployed.verify(bad, self.pin)
            for opts in (dict(keep=self.keep), dict(keep=alias), dict(keep=alias / 'site'),
                         dict(attempts=7), dict(refresh='7&x=1')):
                with self.assertRaises(ValueError):
                    deployed.verify(BASE, self.pin, **opts)
            with self.assertRaises(ValueError):
                deployed.verify(BASE, '')
            self.out.write_bytes(b'previous')
            with self.assertRaises(ValueError):
                deployed.main(['--base', BASE, '--expected', self.pin, '--out', str(self.out)])
            self.assertEqual(self.out.read_bytes(), b'previous')
            open_site.assert_not_called()

    def test_pin_and_entire_manifest_are_checked_before_any_remote_paths(self):
        with patch.object(deployed, 'build_opener') as opener:
            get = opener.return_value.open
            valid = inventory(FILES)
            cases = [(valid, '0' * 64)]
            for path in ('../file', '/root', 'a//x', 'a/.git/config', 'a%2f..', 'file?x',
                         'https://example.org', 'index.html/sub', '.nojekyll', 'SHA256SUMS/sub'):
                raw = inventory({**FILES, path: b'bad'})
                cases.append((raw, sha(raw)))
            for raw in (valid[:-1], valid + valid, inventory({'index.html': b''}), b''):
                cases.append((raw, sha(raw)))
            for raw, pin in cases:
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    get.return_value = response(BASE + 'SHA256SUMS', raw)
                    deployed.verify(BASE, pin, keep=self.keep)
            self.assertEqual(get.call_count, len(cases))
            self.assertEqual({c.args[0] for c in get.call_args_list}, {BASE + 'SHA256SUMS'})
            self.assertFalse(self.keep.exists())

    def test_retry_rechecks_the_manifest_and_all_files_as_one_publication(self):
        def serve(url, timeout):
            name, _, run = url[len(BASE):].partition('?')
            if run == 'run=42-1' and name == 'sample/report.json':
                raise TimeoutError()
            return response(url, self.data[name])

        with patch.object(deployed, 'build_opener') as opener, patch.object(deployed, 'sleep'):
            get = opener.return_value.open
            get.side_effect = serve
            result = deployed.verify(BASE, self.pin, attempts=2, refresh='42', keep=self.keep)
            second = [c.args[0] for c in get.call_args_list if c.args[0].endswith('?run=42-2')]
            self.assertCountEqual(second, [BASE + name + '?run=42-2' for name in result['files']])
            self.assertEqual((self.keep / 'sample/report.json').read_bytes(), FILES['sample/report.json'])
            with patch.object(deployed, 'MAX_FILE', 2), self.assertRaisesRegex(ValueError, 'Oversized'):
                deployed.verify(BASE, self.pin)


def response(url, raw):
    stream = BytesIO(raw)
    stream.status = 200
    stream.geturl = lambda: url
    return stream
