"""End-to-end local path publication with a distinct caller, helper and operation."""
from contextlib import redirect_stderr, redirect_stdout
from html import escape
from io import StringIO
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from portal.__main__ import main
from portal.core import decode, encode, inventory, read, sha
from tools.check_paths import Reader


SOURCES = {
    'inbox.py': b'from relay import forward\n\ndef submit(path):\n    forward(path)\n',
    'relay.py': b'from storage import load\n\ndef forward(name):\n    load(name)\n',
    'storage.py': b'def load(filename):\n    return open(filename)\n',
    'unused.py': b'color = "red"\n',
}


@skipUnless(shutil.which('git'), 'Requires Git')
class ProjectPaths(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.clone = self.base / 'client'
        self.src = self.clone / 'src'
        self.src.mkdir(parents=True)
        self.registry = self.base / 'registry'
        self.paths = self.base / 'paths'
        self.paths.mkdir()
        self.config = self.paths / 'client.json'
        self.git('init', '-q', '--object-format=sha1', '--template=')
        self.release = self.commit('release')
        self.git('tag', 'v1')
        self.cli('add', 'Example/client', '--tag', 'v1', '--git', self.clone,
                 '--registry', self.registry, '--root', 'src')
        self.config.write_bytes(encode(dict(
            project='client', commit=self.release, root='src',
            question='Does the submitted path reach the file reader?',
            query=dict(source=['inbox.py', 3, 12, 'path'], use=['storage.py', 2, 12, 'open'], argument=0))))
        self.options = ['--registry', self.registry, '--paths', self.paths]

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'user.name=Example', '-c',
                                        'user.email=test@example.invalid', *args], cwd=self.clone).decode().strip()

    def commit(self, message, **changes):
        # Every comparison differs from the release only in the files specified.
        for name, raw in {**SOURCES, **changes}.items():
            path = self.src / name
            if raw is None:
                path.unlink()
            else:
                path.write_bytes(raw)
        self.git('add', '--all')
        self.git('commit', '-qm', message)
        return self.git('rev-parse', 'HEAD')

    def cli(self, *args, fail=False):
        output = StringIO()
        with patch.object(sys, 'argv', ['portal', 'projects', *map(str, args)]), \
                redirect_stdout(output), redirect_stderr(output), \
                patch('portal.refresh.github', side_effect=AssertionError('Unexpected HTTP')):
            self.assertEqual(main(), int(fail), output.getvalue())
        return output.getvalue().encode()

    def build(self):
        site = self.base / self.git('rev-parse', 'HEAD')
        self.cli('build', *self.options, '--git', 'client=' + str(self.clone), '--out', site)
        self.cli('check', *self.options, '--site', site)
        folder = site / 'client'
        self.path = folder / 'path.json'
        record = read(self.path)
        self.assertEqual(record, read(folder / 'report.json')['source_path'])
        self.assertIn('path.html', (folder / 'index.html').read_text())
        reader = Reader((folder / 'path.html').read_bytes())
        self.assertEqual(reader.recover(), (record['steps'], record['operation']))
        self.assertEqual(reader.fields['question'], record['question'])
        self.assertEqual(reader.fields['limits'], record['limits'])
        self.assertEqual(reader.fields['state'].lower().replace(' ', '_'), record['review']['state'])
        self.assertIn('path.json', reader.links)
        return record

    def verify(self, *args, fail=False):
        return decode(self.cli('verify-path', *self.options, '--project', 'client', '--git', self.clone,
                               '--report', self.path, *args, fail=fail))

    def test_reader_and_agent_get_the_same_release_and_limits(self):
        record = self.build()
        self.assertEqual(record['project']['commit'], self.release)
        self.assertEqual(record['review']['state'], 'unchanged')
        self.assertEqual([(step['role'], step['function'], step['name']) for step in record['steps']], [
            ('parameter', 'submit', 'path'), ('argument', 'submit', 'path'),
            ('parameter', 'forward', 'name'), ('argument', 'forward', 'name'),
            ('parameter', 'load', 'filename'), ('use', 'load', 'filename')])
        self.assertEqual(record['operation']['name'], 'open')
        for row in [*record['steps'], record['operation']]:
            self.assertEqual(row['url'], f"https://github.com/Example/client/blob/{self.release}/{row['path']}#L{row['line']}")
        # A local edit must not override the Git release.
        (self.src / 'storage.py').write_text('raise RuntimeError("working copy should never run")\n')
        agent = self.verify('--expected', sha(self.path.read_bytes()))
        self.assertEqual(agent['verification']['independent_digest'], 'match')
        self.assertEqual(agent['verification']['source_replay'], 'match')
        for field in ('steps', 'operation', 'limits', 'review'):
            self.assertEqual(agent[field], record[field])

    def test_only_dependent_files_trigger_review_even_when_the_last_line_stays_identical(self):
        baseline = self.build()
        for file, change, expected in (
            ('inbox.py', SOURCES['inbox.py'].replace(b'forward(path)', b'forward("fixed")'), 'modified'),
            ('relay.py', SOURCES['relay.py'].replace(b'load(name)', b'load("fixed")'), 'modified'),
            ('unused.py', b'color = "blue"\n', 'unchanged'),
            ('relay.py', b'def incomplete(:\n', 'unavailable'),
            ('relay.py', None, 'removed'),
        ):
            with self.subTest(file=file, status=expected):
                branch = self.commit(file, **{file: change})
                record = self.build()
                self.assertEqual(record['steps'], baseline['steps'])
                self.assertEqual(record['operation'], baseline['operation'])
                state = 'unchanged' if file == 'unused.py' else 'review_required'
                self.assertEqual(record['review']['commit'], branch)
                self.assertEqual(record['review']['state'], state)
                deps = {row['path']: row for row in record['dependencies']}
                self.assertEqual(set(deps), {'src/inbox.py', 'src/relay.py', 'src/storage.py'})
                for path, row in deps.items():
                    name = Path(path).name
                    raw = change if name == file else SOURCES[name]
                    self.assertEqual(row['sha256'], sha(SOURCES[name]))
                    self.assertEqual(row['status'], expected if file == name else 'unchanged')
                    self.assertEqual(row['branch_sha256'], sha(raw) if raw is not None else None)
                agent = self.verify()
                self.assertEqual(agent['verification']['source_replay'], 'match')
                self.assertEqual(agent['review'], record['review'])

    def test_replay_rejects_a_forged_path_even_with_a_new_digest(self):
        self.commit('branch helper changed', **{'relay.py': SOURCES['relay.py'] + b'# changed\n'})
        self.build()
        raw = self.path.read_bytes()
        self.assertEqual(self.verify('--expected', '0' * 64, fail=True)['verification']['independent_digest'], 'mismatch')
        for field in ('step', 'limit', 'operation', 'review', 'dependency'):
            with self.subTest(field=field):
                record = decode(raw)
                if field == 'step':
                    record['steps'][2]['column'] += 1
                elif field == 'limit':
                    record['limits'] = 'No uncertainty.'
                elif field == 'operation':
                    record['operation']['argument'] = 1
                elif field == 'review':
                    record['review']['state'] = 'unchanged'
                else:
                    record['dependencies'] = [d for d in record['dependencies'] if d['path'] != 'src/relay.py']
                forged = encode(record)
                self.path.write_bytes(forged)
                result = self.verify('--expected', sha(forged), fail=True)
                self.assertNotEqual(result['verification']['source_replay'], 'match')

    def test_rehashed_site_cannot_display_different_limits_to_a_reader(self):
        record = self.build()
        site = self.path.parents[1]
        page = self.path.with_suffix('.html')
        raw = page.read_bytes()
        original = escape(record['limits']).encode()
        self.assertIn(original, raw)
        page.write_bytes(raw.replace(original, b'Different limits.'))
        files = {p.relative_to(site).as_posix(): p.read_bytes() for p in site.rglob('*') if p.is_file()}
        (site / 'SHA256SUMS').write_bytes(inventory(files))
        self.cli('check', *self.options, '--site', site, fail=True)

    def test_configuration_is_bound_to_the_release_and_question(self):
        self.build()
        config = read(self.config)
        for change in (dict(commit='0' * 40), dict(question='Did the file open?')):
            with self.subTest(change=change):
                self.config.write_bytes(encode(dict(config, **change)))
                self.cli('check', *self.options, '--site', self.path.parents[1], fail=True)
                self.verify(fail=True)
