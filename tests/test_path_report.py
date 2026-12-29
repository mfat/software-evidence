"""CLI integration on a separate local repository, including new and stale revisions."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from portal import path_report
from portal.core import BASE, decode, encode, sha


class PinnedPath(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.src = self.repo / 'lib #1'
        self.src.mkdir()
        self.query = dict(source=['client.py', 2, 12, 'path'], use=['files.py', 2, 12, 'open'], argument=0)
        self.git('init', '-q', '--template=', '--object-format=sha1')
        (self.repo / 'files.py').write_text('raise RuntimeError("wrong import root")\n')
        (self.src / 'files.py').write_text('def read(value):\n    return open(value)\n')
        self.first = self.revise('    read(path)')
        self.git('tag', 'v1')
        self.second = self.revise('    path = "PRIVATE-LITERAL"\n    read(path)')
        (self.src / 'client.py').write_text('invalid local edit :\n')

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'user.name=Example', '-c',
                                        'user.email=fixture@example.invalid', *args], cwd=self.repo).decode().strip()

    def revise(self, body):
        (self.src / 'client.py').write_text('from files import read\ndef submit(path):\n' + body + '\n')
        self.git('add', '--all')
        self.git('commit', '-qm', 'revision')
        return self.git('rev-parse', 'HEAD')

    def cli(self, commit, query=None):
        path = self.repo / 'question.json'
        path.write_bytes(encode(self.query if query is None else query))
        return subprocess.run([sys.executable, '-B', '-S', '-m', 'portal', 'projects', 'trace',
                               '--git', str(self.repo), '--repo', 'example/client', '--commit', commit,
                               '--root', self.src.name, '--query', str(path)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=BASE, timeout=15)

    def test_pinned_objects_outside_worktree_and_private_statements(self):
        old, new = self.cli(self.first), self.cli(self.second)
        for run in (old, new):
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertNotIn(b'PRIVATE-LITERAL', run.stdout)
        a, b = decode(old.stdout), decode(new.stdout)
        self.assertEqual(a['answer']['result'], 'reaches')
        self.assertEqual(b['answer']['result'], 'does_not_reach')
        self.assertEqual(b['answer']['boundary'], ['client.py', 3, 5])
        self.assertEqual(b['answer']['path'], [])
        self.assertEqual(set(a['files']), {'client.py', 'files.py'})
        self.assertNotEqual(a['files']['client.py'], b['files']['client.py'])
        self.assertEqual(a['files']['files.py'], sha((self.src / 'files.py').read_bytes()))
        self.assertEqual(a['links']['use'],
                         f'https://github.com/example/client/blob/{self.first}/lib%20%231/files.py#L2')
        self.assertEqual(len(a['links']['path']), 4)
        self.assertTrue(all(self.first in u for u in a['links']['path']))
        self.assertEqual(old.stdout, self.cli(self.first).stdout)

    def test_wrong_commit_or_slot_and_unsafe_root_fail_closed(self):
        for commit, query in [('v1', None), (self.first[:8], None), ('a'*40, None),
                              (self.first, dict(self.query, argument=1))]:
            with self.subTest(commit=commit):
                result = self.cli(commit, query)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)
        for root in ('../lib', 'lib/.', '', '/lib', 'lib//src'):
            with self.assertRaises(ValueError):
                path_report.report(self.repo, 'example/client', self.first, root, self.query)

    def test_wrong_type_and_unreadable_blob_never_count_as_negative(self):
        (self.src / 'files.py').write_bytes(b'\0')
        bad = self.revise('    read("unused")')
        with self.assertRaises(ValueError):
            path_report.report(self.repo, 'example/client', bad, self.src.name, self.query)
        with self.assertRaises(ValueError):
            path_report.report(self.repo, 'example/client', self.git('rev-parse', 'HEAD^{tree}'),
                               self.src.name, self.query)
