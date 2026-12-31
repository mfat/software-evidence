"""Test the inventory Git boundary using only disposable local repositories."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from portal import inventory_git as inv, curated_git


@unittest.skipUnless(shutil.which("git"), "Git not installed")
class InventoryGit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "clone"
        self.root.mkdir()
        self.git("init","-q","--template=","--object-format=sha1")
        for path, content in {
            "src/sshpilot/sub/b.py": b"from pathlib import Path\n",
            "src/sshpilot/a.py": b"print('a')\n", "src/sshpilot/empty.py": b"",
            "run.py": b"print('run')\n", "src/sshpilot/tests/ignored.py": b"ignore",
            "scripts/a.py": b"ignore", "tests/test.py": b"ignore",
            "src/flick.c": b"int main(void) {}\n", "plugin-api/sub/api.h": b"#pragma once\n",
            "src/scripts/script.c": b"ignore", "tests/example.c": b"ignore",
            "src/sshpilot/bin.py": b"\0other", "src/pointer.h": b"version https://git-lfs.github.com/spec/v1\n",
        }.items():
            target=self.root/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(content)
        self.git("add","--all")
        self.git("commit","-qm","fixture")
        self.commit=self.git("rev-parse","HEAD")
        self.data={"projects":{"sshpilot":{"repo":"mfat/sshpilot","commit":self.commit}}}
        self.snapshot={"sshpilot":{"main_sha":self.commit}}
        self.local={"sshpilot":self.root}

    def git(self,*args):
        env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM="1")
        return subprocess.check_output(["git","-c","user.name=Fixture","-c","user.email=git@example.invalid",
                                        *args], cwd=self.root, env=env,text=True).strip()

    def test_local_order_scope_and_dirty_worktree(self):
        (self.root/"src/sshpilot/a.py").write_bytes(b"untracked edits")
        with curated_git.repositories(self.data,self.snapshot,local=self.local) as roots:
            files = list(curated_git.source_files(roots["sshpilot"],self.commit,"sshpilot"))
        self.assertEqual([r[0] for r in files],[
            "run.py","src/sshpilot/a.py","src/sshpilot/bin.py","src/sshpilot/empty.py","src/sshpilot/sub/b.py"])
        self.assertEqual(files[1][2:],(b"print('a')\n",""))
        self.assertEqual(files[2][2:],(None,"Binary content"))
        self.assertEqual(files[3][2:],(b"",""))
        self.assertEqual(files[1][1],self.git("rev-parse","HEAD:src/sshpilot/a.py"))
        self.assertTrue(self.root.is_dir())

    def test_limits_and_batches(self):
        with patch.object(inv,"_MAX_BYTES",13), patch.object(inv,"_BATCH_BYTES",1):
            files=list(curated_git.source_files(self.root,self.commit,"sshpilot"))
            self.assertEqual(files[0][3],"")
            self.assertIn("byte limit",files[1][3])
        with patch.object(inv,"_MAX_SIZE",4):
            self.assertIn("file limit",next(curated_git.source_files(self.root,self.commit,"sshpilot"))[3])
        with patch.object(inv,"_MAX_FILES",1):
            self.assertIn("count limit",list(curated_git.source_files(self.root,self.commit,"sshpilot"))[1][3])

    def test_c_scope_and_lfs(self):
        files=list(curated_git.source_files(self.root,self.commit,"flickterm"))
        self.assertEqual([r[0] for r in files],["plugin-api/sub/api.h","src/flick.c","src/pointer.h"])
        self.assertEqual(files[-1][2:],(None,"Git LFS pointer"))

    @unittest.skipIf(os.name=="nt","symlink permissions")
    def test_symlink_not_followed(self):
        (self.root/"src/sshpilot/link.py").symlink_to("a.py")
        self.git("add","--all")
        self.git("commit","-qm","symlink")
        files=list(curated_git.source_files(self.root,self.git("rev-parse","HEAD"),"sshpilot"))
        link=next(f for f in files if f[0].endswith("link.py"))
        self.assertIsNone(link[2])
        self.assertIn("Non-regular",link[3])

    def test_reject_invalid_inputs_and_unknown_commits(self):
        for bad in ("HEAD","bad","-h","0"*40,self.git("rev-parse","HEAD:run.py")):
            with self.assertRaises(ValueError):
                list(curated_git.source_files(self.root,bad,"sshpilot"))
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"false"}):
            for options in ({},{"fetch":True},{"local":{}},{"local":self.local,"fetch":True}):
                with self.assertRaises(ValueError), curated_git.repositories(self.data,self.snapshot,**options):
                    self.fail()
        self.snapshot["sshpilot"]["main_sha"]="1"*40
        with self.assertRaises(ValueError), curated_git.repositories(self.data,self.snapshot,local=self.local):
            self.fail()

    def test_fetch_only_fixed_sha_and_host(self):
        self.snapshot["sshpilot"]["main_sha"]="1"*40
        with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","GITHUB_TOKEN":"unused"}), \
                patch("portal.inventory_git.subprocess.run") as run:
            run.return_value.stdout=b"commit\n"
            with curated_git.repositories(self.data,self.snapshot,fetch=True) as paths:
                path=paths["sshpilot"]
                self.assertTrue(path.is_dir())
            self.assertFalse(path.exists())
            fetch=next(c for c in run.call_args_list if "fetch" in c.args[0])
            self.assertEqual(fetch.args[0][-3:],
                             ["https://github.com/mfat/sshpilot.git",*sorted([self.commit,"1"*40])])
            self.assertNotIn("GITHUB_TOKEN",fetch.kwargs["env"])
            self.assertEqual(fetch.kwargs["env"]["GIT_ALLOW_PROTOCOL"],"https")
            self.data["projects"]["sshpilot"]["repo"]="untrusted/other"
            with self.assertRaises(ValueError), curated_git.repositories(self.data,self.snapshot,fetch=True):
                self.fail()

    def test_corrupt_blob_fails(self):
        oid="0"*40
        with patch("portal.inventory_git._git",return_value=(oid+" blob 2\nab\n").encode()):
            with self.assertRaisesRegex(ValueError,"identity mismatch"):
                list(inv._read_batch(self.root,[("src/a.c",oid,2,"")]))

    def test_automated_records_replay_from_git_even_with_local_edits(self):
        from portal import architecture,generated
        for key,path,source in [
            ('sshpilot','run.py',b'import subprocess\nsubprocess.run(argv, shell=False)\n'),
            ('flickterm','src/flick.c',b'void report(void) { kill(pid, 0); }\n')]:
            (self.root/path).write_bytes(source)
            self.git('add',path)
            self.git('commit','-qm','fixture for '+key)
            commit=self.git('rev-parse','HEAD')
            f=next(f for f in architecture.scan_revision(self.root,commit,key)['files'] if f['path']==path)
            call,=f['calls']
            obj=generated.record(key,commit,f,call)
            self.assertIsNotNone(obj['rule'])
            (self.root/path).write_bytes(b'dirty tree')
            self.assertEqual(generated.reproduce(key,self.root,commit,obj['id'])['source'],obj)
            with self.assertRaisesRegex(ValueError,'did not reproduce'):
                generated.reproduce(key,self.root,self.commit,obj['id'])
