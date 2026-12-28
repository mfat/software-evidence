"""Offline coverage of publication identity, deterministic selection and source minimization."""
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from portal import agent_queue as q, architecture, generated
from portal.core import encode, load, sha


def publication():
    projects = {}
    for key, pin in load()[0]['projects'].items():
        release = dict(commit=pin['commit'], records=[], queue=[])
        projects[key] = dict(repo=pin['repo'], tag=pin['tag'], release=release)
        for i, symbol in enumerate(['other', 'urllib.request.urlopen', 'subprocess.run', 'another'], 1):
            call = dict(line=i, end=i, column=1, symbol=symbol, function='request',
                        category='network', span='a' * 64)
            row = generated.record(key, pin['commit'], dict(path='src/file', blob='b' * 40), call)
            release['records'].append(dict(row, state='unresolved', note=None))
            release['queue'].append(row['id'])
    return dict(projects=projects, schema='software-evidence/generated/1')


def catalog(raw):
    return encode(dict(schema='software-evidence/1', architecture=dict(
        generated=dict(path='architecture/evidence.json', sha256=sha(raw)))))


class Queue(TestCase):
    def test_two_fixed_reads_no_redirects_or_token(self):
        raw = encode(publication())
        requests = []
        replies = iter([catalog(raw), raw])

        def respond(req, timeout):
            self.assertTrue(0 < timeout <= 20)
            self.assertFalse(req.has_header('Authorization'))
            requests.append(req.full_url)
            reply = BytesIO(next(replies))
            reply.status = 200
            reply.geturl = lambda: req.full_url
            return reply

        with patch.object(q, 'build_opener') as build:
            build.return_value.open.side_effect = respond
            self.assertEqual(q.live_queue(), publication())
            for args, _ in build.call_args_list:
                proxy, redirects = args
                self.assertEqual(proxy.proxies, {})
                self.assertIsNone(redirects.redirect_request())
        self.assertEqual(requests, ['https://mfat.github.io/software-evidence/' + name
                                    for name in ('catalog.json', 'architecture/evidence.json')])

    def test_bounded_read_and_redirect_rejection(self):
        for status, destination, size in [(302, 'catalog.json', 0), (200, 'other', 0),
                                           (200, 'catalog.json', 65537)]:
            reply = BytesIO(b'x' * size)
            reply.status = status
            reply.geturl = lambda: q._BASE + destination
            with patch.object(q, 'build_opener') as build, self.assertRaises(ValueError):
                build.return_value.open.return_value = reply
                q._get('catalog.json')

    def test_checksum_pins_and_record_identity(self):
        raw = encode(publication())
        with patch.object(q, '_get', side_effect=[catalog(raw), raw + b' ']), self.assertRaises(ValueError):
            q.live_queue()
        with patch.object(q, '_get', return_value=catalog(raw).replace(
                b'architecture/evidence.json', b'https://example.invalid/')) as get, self.assertRaises(ValueError):
            q.live_queue()
        get.assert_called_once_with('catalog.json')
        for problem in ('repo', 'tag', 'commit', 'record', 'duplicate', 'unbound'):
            doc = publication()
            project = doc['projects']['sshpilot']
            release = project['release']
            if problem in ('repo', 'tag'):
                project[problem] = 'wrong'
            elif problem == 'commit':
                release['commit'] = '0' * 40
            elif problem == 'record':
                release['records'][0]['line'] += 1
            else:
                release['queue'][0] = release['queue'][1] if problem == 'duplicate' else '0' * 64
            raw = encode(doc)
            with self.subTest(problem=problem), patch.object(q, '_get', side_effect=[catalog(raw), raw]), \
                    self.assertRaises(ValueError):
                q.live_queue()

    def test_calendar_cycle_and_exclusions(self):
        day = date(2026, 12, 28)
        doc = publication()
        for key, project in doc['projects'].items():
            view = project['release']
            selected = [q.select(doc, key, day + timedelta(days=i)) for i in range(5)]
            self.assertEqual({r['id'] for r in selected[:4]}, set(view['queue']))
            self.assertEqual(selected[0]['symbol'], 'urllib.request.urlopen')
            self.assertIs(selected[0], selected[4])
            view['records'].reverse()
            view['queue'].reverse()
            self.assertIs(q.select(doc, key, day), selected[0])
            selected[0]['investigation'] = {'outcome': 'error'}
            selected[1]['note'] = 'has-a-note'
            selected[2]['state'] = 'source_match'
            self.assertIs(q.select(doc, key, day), selected[3])
            view['queue'].remove(selected[3]['id'])
            self.assertIsNone(q.select(doc, key, day))

    def test_opaque_literals_comments_and_columns(self):
        samples = {
            'python': ('a = "HIDDEN"; b = f"HIDDEN {key}"; run(15)  # HIDDEN\n'
                       'c = """HIDDEN\nHIDDEN"""\nd = 123456789\n'),
            'c': ('/* HIDDEN */ p = "HIDDEN"; run(15); // HIDDEN\n'
                  '#define HIDDEN "HIDDEN"\nint d = 123456789;\n'),
        }
        for language, text in samples.items():
            lines = q.sanitized(text, language)
            self.assertNotIn('HIDDEN', str(lines))
            self.assertNotIn('123456789', str(lines))
            self.assertEqual(lines[0].index('run(15)'), text.index('run(15)'))
        odd = 'github_pat_ABCDEFGHIJKLMNOP'
        self.assertNotIn(odd, q.sanitized(odd + ' = 1', 'python')[0])

    def test_large_function_preserves_control_and_target(self):
        text = 'def test(url):\n' + ('    handle_long_input_without_contacting_service(url)\n' * 130)
        text += '    if enabled:\n        return request(url)\n'
        excerpt = q._excerpt(text, 'python', dict(function='test', line=133, end=133))
        self.assertLessEqual(len(encode(excerpt['lines'])), 4000)
        self.assertIn(132, excerpt['decisions'])
        self.assertEqual(dict(excerpt['lines'])[133], '        return request(url)')
        self.assertEqual(excerpt['function'], [1, 133])

    @skipUnless(shutil.which('git'), 'Git missing')
    def test_git_replay_ignores_worktree_and_remote_text(self):
        samples = {
            'sshpilot': ('src/sshpilot/request.py', 'raise RuntimeError("HIDDEN")\n'
                         'import urllib.request\ndef retrieve(url):\n    if url:\n'
                         '        return urllib.request.urlopen(url, timeout=15)\n'),
            'flickterm': ('src/sample.c', 'void show(void)\n{\n  if (present)\n'
                          '    gtk_uri_launcher_launch(launcher, window, NULL, NULL, NULL);\n}\n'),
        }
        with TemporaryDirectory() as name:
            root = Path(name)
            def git(*args):
                return subprocess.check_output(['git', '-c', 'user.name=Fixture',
                    '-c', 'user.email=git@example.invalid', *args], cwd=root, text=True).strip()
            git('init', '-q', '--template=', '--object-format=sha1')
            for path, text in samples.values():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text)
            git('add', 'src')
            git('commit', '-qm', 'fixture')
            commit = git('rev-parse', 'HEAD')
            for key, (path, text) in samples.items():
                source, = architecture.scan_revision(root, commit, key)['files']
                call, = source['calls']
                row = generated.record(key, commit, source, call)
                remote = dict(row, state='unresolved', note=None, reproduce='HIDDEN', extra='HIDDEN')
                (root / path).write_text('HIDDEN')
                pins = dict(projects={key: dict(commit=commit)})
                with patch.object(q, 'load', return_value=(pins, {})):
                    result = q.prepare(remote, root)
                    self.assertEqual(result['record'], row)
                    self.assertEqual(result['filesha256'], sha(text.encode()))
                    self.assertNotIn('HIDDEN', str(result))
                    self.assertIn(row['line'], dict(result['lines']))
                    self.assertIn(row['line'] - 1, result['decisions'])
                    # Even a self-consistent remote identity must match the pinned file.
                    fake = generated.record(key, commit, source, dict(call, span='f' * 64))
                    with self.assertRaises(ValueError):
                        q.prepare(dict(fake, state='unresolved', note=None), root)
