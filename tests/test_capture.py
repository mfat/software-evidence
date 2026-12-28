"""Exercise the standalone source capture CLI against a disposable local repository."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from portal.git_objects import verify_git


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "capture.py"


@unittest.skipUnless(shutil.which("git"), "requires Git")
class CaptureTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.repo = Path(sandbox.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q", "--object-format=sha1", "--template=")
        self.path = "src/[file] name.txt"
        (self.repo / "src").mkdir()
        (self.repo / self.path).write_bytes("skip\nπ\r\n\nend\n".encode())
        (self.repo / "binary").write_bytes(b"raw\0bytes")
        (self.repo / "invalid").write_bytes(b"\xff\n")
        self.git("add", ".")
        self.git("update-index", "--add", "--cacheinfo", "120000",
                 self.git("rev-parse", ":binary"), "link")
        self.git("commit", "-qm", "fixture")
        self.git("tag", "-am", "annotated", "v1")
        self.git("tag", "release/v1")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
            cwd=self.repo, env=self.env, text=True, stderr=subprocess.PIPE).strip()

    def invoke(self, **changes):
        options = dict(git=str(self.repo), tag="v1", path=self.path, lines="2:4",
                       kind="test", explain="Testing exact excerpts.")
        options.update(changes)
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *[f"--{k}={v}" for k, v in options.items()]],
            cwd=self.repo, env=self.env, capture_output=True, text=True)

    def test_capture_round_trip(self):
        (self.repo / self.path).write_bytes(b"unsaved changes")
        commit = self.git("rev-parse", "HEAD")
        blob = self.git("rev-parse", "HEAD:" + self.path)
        self.git("commit", "--allow-empty", "-qm", "newer")
        for tag in ("v1", "release/v1"):
            with self.subTest(tag=tag):
                result = self.invoke(tag=tag)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr.strip(), commit)
                source = json.loads(result.stdout)
                self.assertEqual(source, dict(kind="test", path=self.path, lines=[2, 4],
                                              blob=blob, explain="Testing exact excerpts.",
                                              excerpt="π\r\n\nend"))
                rows = verify_git(dict(tag=tag, commit=commit, sources=[source]), self.repo)
                self.assertTrue(all(row["state"] == "match" for row in rows))

    def test_bad_requests_produce_no_json(self):
        self.git("branch", "branch-only")
        for options in (dict(tag="branch-only"), dict(tag="v1^{commit}"), dict(tag="--help"),
                        dict(path="../src"), dict(path="src"), dict(path="missing"),
                        dict(path="link", lines="1:1"), dict(path="binary", lines="1:1"),
                        dict(path="invalid", lines="1:1"), dict(lines="1:5"), dict(lines="4:1"),
                        dict(lines="0:2"), dict(lines="1:2:3"), dict(explain=" "), dict(kind="other")):
            with self.subTest(options=options):
                result = self.invoke(**options)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
