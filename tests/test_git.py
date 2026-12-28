"""Git integration tests use only temporary, local objects."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from portal.git_objects import verify_git


@unittest.skipUnless(shutil.which("git"), "requires Git")
class GitChecks(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.work = self.root / "repo"
        self.work.mkdir()
        self.git("init", "-q", "--object-format=sha1", "--template=")
        self.file = self.work / "some [text].txt"
        self.file.write_bytes(b"alpha\n\nthird\nlast")
        self.git("add", "--", self.file.name)
        self.git("commit", "-qm", "fixture")
        commit = self.git("rev-parse", "HEAD")
        self.git("tag", "v1")
        self.source = dict(path=self.file.name, lines=[2, 4],
                           blob=self.git("rev-parse", "HEAD:" + self.file.name),
                           excerpt="\nthird\nlast")
        self.record = dict(tag="v1", commit=commit, sources=[self.source])

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.check_output(
            ["git", "--literal-pathspecs", "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.invalid", *args],
            env=env, cwd=self.work, text=True, stderr=subprocess.PIPE).strip()

    def states(self):
        return {row["check"]: row["state"] for row in verify_git(self.record, self.work)}

    def test_tag_kinds_and_dirty_worktree(self):
        self.git("tag", "-am", "release", "release/v1")
        self.file.write_text("uncommitted content", encoding="utf-8")
        for tag in ("v1", "release/v1"):
            self.record["tag"] = tag
            self.assertEqual(self.states(), {"tag": "match", "commit": "match",
                                             "source[0]": "match"})

    def test_wrong_source_and_second_reference(self):
        self.record["sources"].append(dict(self.source, lines=[1, 1], excerpt="alpha"))
        self.source["blob"] = "1" * 40
        states = self.states()
        self.assertEqual(states["source[0]"], "mismatch")
        self.assertEqual(states["source[1]"], "match")

    def test_invalid_inputs(self):
        for change in (dict(path="missing"), dict(path="../outside"), dict(path="/outside"),
                       dict(path="foo\x00"), dict(path=":(glob)*"), dict(path="*"),
                       dict(lines=[0, 1]), dict(lines=[3, 1]), dict(lines=[1, 5]),
                       dict(lines=[True, 1]), dict(excerpt="third\nlast"),
                       dict(blob="HEAD"), dict(excerpt=None)):
            with self.subTest(change=change):
                self.record["sources"] = [dict(self.source, **change)]
                self.assertEqual(self.states()["source[0]"], "mismatch")

    def test_unavailable_or_moved_tag_does_not_replace_pinned_commit(self):
        self.git("tag", "-d", "v1")
        self.assertEqual(self.states()["tag"], "incomplete")
        self.git("commit", "-q", "--allow-empty", "-m", "later")
        self.git("tag", "v1")
        self.assertEqual(self.states(), {"tag": "mismatch", "commit": "match",
                                         "source[0]": "match"})

    def test_no_enclosing_repository_fallback(self):
        self.work = self.work / "empty"
        self.assertEqual({row["state"] for row in verify_git(self.record, self.work)}, {"incomplete"})
        self.work.mkdir()
        self.assertEqual({row["state"] for row in verify_git(self.record, self.work)}, {"incomplete"})

    def test_without_git(self):
        with patch("portal.git_objects.shutil.which", return_value=None):
            self.assertEqual(set(self.states().values()), {"incomplete"})

    def test_missing_commit_and_wrong_type(self):
        self.record["commit"] = "0" * 40
        self.assertEqual(self.states()["commit"], "incomplete")
        self.record["commit"] = self.source["blob"]
        self.assertEqual(self.states()["commit"], "mismatch")

    def test_no_replacements_or_external_git_environment(self):
        self.file.write_bytes(b"different")
        substitute = self.git("hash-object", "-w", self.file.name)
        self.git("replace", self.source["blob"], substitute)
        with patch.dict(os.environ, {"GIT_DIR": str(self.root / "missing")}):
            self.assertEqual(set(self.states().values()), {"match"})

    def test_final_lf_binary_and_symlink(self):
        for content, mode, lines, expected in (
            (b"one\ntwo\n", "100644", [1, 2], "match"),
            (b"one\ntwo\n", "100755", [1, 3], "mismatch"),
            (b"one\x00two", "100644", [1, 1], "mismatch"),
            (b"../target", "120000", [1, 1], "mismatch"),
        ):
            with self.subTest(content=content, mode=mode):
                self.file.write_bytes(content)
                oid = self.git("hash-object", "-w", self.file.name)
                self.git("update-index", "--add", "--cacheinfo", mode, oid, "test")
                self.git("commit", "-qm", "change")
                self.git("tag", "-f", "v1")
                self.record.update(commit=self.git("rev-parse", "HEAD"),
                                   sources=[dict(path="test", lines=lines, blob=oid)])
                self.assertEqual(self.states()["source[0]"], expected)


if __name__ == "__main__":
    unittest.main()
