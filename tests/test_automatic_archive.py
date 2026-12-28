"""Exercise the receipt writer against disposable bare repositories only."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from portal import automatic_archive as archive
from portal.core import encode, sha


@unittest.skipUnless(shutil.which('git'), 'Requires Git')
class AutomaticArchive(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'checkout'
        self.remote = Path(tmp.name)/'receiver'
        self.receipt = dict(project='sshpilot', run=42, attempt=1, result='pass')
        self.token = 'synthetic-credential'
        self.before_push = None
        env = patch.dict(os.environ, EVIDENCE_HISTORY_PIN='', GIT_TRACE='1')
        env.start()
        self.addCleanup(env.stop)
        self.real_run = subprocess.run
        for repo in self.root, self.remote:
            repo.mkdir()
            self.git(repo, 'init', '--bare', '--template=', '--object-format=sha1', '-q')
        # The mock redirects the only allowed authenticated commands to a local
        # path, including tests for concurrent changes during the push.
        process = patch.object(archive.subprocess, 'run', self.local_only)
        process.start()
        self.addCleanup(process.stop)

    def git(self, root, *args, data=b''):
        return self.real_run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                              *args], cwd=root, env=dict(PATH='/usr/bin:/bin', HOME=str(root),
                              GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                              GIT_ALLOW_PROTOCOL='file'), input=data, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, check=True).stdout.strip().decode()

    def local_only(self, command, **kwargs):
        env = kwargs['env']
        self.assertNotIn('GIT_TRACE', env)
        self.assertNotIn(self.token, repr(command))
        if env['GIT_ALLOW_PROTOCOL'] == 'https':
            self.assertIn('https://github.com/mfat/software-evidence.git', command)
            self.assertNotIn('--force', command)
            self.assertNotEqual(kwargs['cwd'], self.root)
            self.assertIn('Authorization: Basic ', env['GIT_CONFIG_VALUE_0'])
            if 'push' in command:
                self.assertRegex(command[-1], r'^[a-f0-9]{40}:refs/heads/evidence-history$')
                if self.before_push:
                    self.before_push()
            else:
                self.assertIn('ls-remote', command)
            command = [str(self.remote) if s == archive._URL else s for s in command]
        else:
            self.assertNotIn('GIT_CONFIG_VALUE_0', env)
        kwargs['env'] = dict(env, GIT_ALLOW_PROTOCOL='file')
        return self.real_run(command, **kwargs)

    def append(self, *receipts):
        return archive.append_batch(self.root, list(receipts), token=self.token)

    def fetch(self):
        self.git(self.root, 'fetch', '-q', str(self.remote), archive._REMOTE + ':' + archive._LOCAL)

    def plant(self, entries, *, parents=(), outside=False, message='fixture'):
        rows = []
        for raw, name, mode in entries:
            blob = self.git(self.root, 'hash-object', '-w', '--stdin', data=raw)
            rows.append(f'{mode} blob {blob}\t{name or sha(raw)}.json\n')
        tree = self.git(self.root, 'mktree', data=''.join(rows).encode())
        if not outside:
            tree = self.git(self.root, 'mktree', data=f'040000 tree {tree}\trecords\n'.encode())
        args = [arg for parent in parents for arg in ('-p',parent)]
        tip = self.git(self.root, 'commit-tree', tree, *args, '-m', message)
        self.git(self.root, 'update-ref', archive._LOCAL, tip)
        return tip

    def test_create_repeat_and_append_without_touching_checkout(self):
        self.assertEqual(archive.read_archive(self.root), (None, []))
        other = dict(self.receipt, project='flickterm')
        first = self.append(self.receipt, other)
        self.assertEqual(archive.read_archive(self.root), (None, []))
        self.fetch()
        tip, items = archive.read_archive(self.root)
        self.assertEqual(tip, first)
        self.assertCountEqual(items, [other, self.receipt])
        self.assertEqual(self.append(other, self.receipt), first)
        second = dict(self.receipt, attempt=2)
        tip = self.append(second, self.receipt)
        self.fetch()
        with patch.dict(os.environ, EVIDENCE_HISTORY_PIN=first):
            self.assertEqual(archive.read_archive(self.root), (tip, items + [second]))
        self.assertEqual(self.git(self.remote, 'rev-parse', tip+'^'), first)
        self.assertFalse((self.root/'index').exists())

    def test_duplicate_conflict_and_bad_identity_fail_before_publish(self):
        self.append(self.receipt)
        self.fetch()
        with patch.object(archive, '_publish') as publish:
            for changes in (dict(project='../bad'), dict(run=True), dict(attempt=0),
                            dict(run=10**18), dict(result='fail'), dict(result='x'*16384)):
                with self.subTest(changes=list(changes)), self.assertRaises(ValueError):
                    self.append(dict(self.receipt, **changes))
            with self.assertRaises(ValueError):
                self.append(self.receipt, self.receipt)
            with self.assertRaises(ValueError):
                archive.append_batch(self.root, [self.receipt], token='bad\ncredential')
            with patch.object(archive, '_MAX_BYTES', len(encode(self.receipt))), self.assertRaises(ValueError):
                self.append(dict(self.receipt, run=43))
            publish.assert_not_called()

    def test_missing_or_replaced_pinned_history_and_stale_ref(self):
        with patch.dict(os.environ, EVIDENCE_HISTORY_PIN='a'*40), self.assertRaises(ValueError):
            archive.read_archive(self.root)
        self.append(self.receipt)
        with self.assertRaisesRegex(ValueError, 'changed since checkout'):
            self.append(dict(self.receipt, run=43))
        self.fetch()
        with patch.dict(os.environ, EVIDENCE_HISTORY_PIN='a'*40), self.assertRaises(ValueError):
            archive.read_archive(self.root)
        self.before_push = lambda: self.git(self.remote, 'update-ref', '-d', archive._REMOTE)
        with self.assertRaisesRegex(ValueError, 'Git operation failed'):
            self.append(dict(self.receipt, run=44))
        self.assertEqual(self.git(self.remote, 'for-each-ref'), '')

    def test_invalid_tree_or_payload_is_rejected(self):
        valid = encode(self.receipt)
        for entries, outside in [
            ([], False), ([(valid,None,'100644')], True),
            ([(valid,None,'100755')], False), ([(valid,None,'120000')], False),
            ([(valid,'0'*64,'100644')], False), ([(valid,'unexpected','100644')], False),
            ([(valid+b' ',None,'100644')], False), ([(b'{' + b'"run":1,'+valid[1:],None,'100644')], False),
            ([(b'X'*16385,None,'100644')], False), ([(encode(dict(self.receipt,run=False)),None,'100644')], False),
            ([(valid,None,'100644'),(encode(dict(self.receipt,result='fail')),None,'100644')],False)
        ]:
            self.plant(entries, outside=outside)
            with self.assertRaises(ValueError):
                archive.read_archive(self.root)

    def test_deletion_edit_empty_commit_and_merge_rejected_even_if_tip_looks_valid(self):
        original = encode(self.receipt)
        first = (original, None, '100644')
        second = (encode(dict(self.receipt,run=43)), None, '100644')
        start = self.plant([first])
        for entries in ([second], [(second[0],sha(original),'100644')], [first]):
            changed = self.plant(entries, parents=[start])
            self.plant([first, second], parents=[changed])
            with self.assertRaises(ValueError):
                archive.read_archive(self.root)
        other = self.plant([second], message='unrelated')
        self.plant([first, second], parents=[start, other])
        with self.assertRaises(ValueError):
            archive.read_archive(self.root)
