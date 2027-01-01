import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from portal import core
from portal import qa_dual as dual
from portal import qa_inventory as inv
from portal import qa_protocol as protocol


class Dual(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.repo = self.root / "target"
        self.repo.mkdir()
        (self.repo / "fruit.py").write_text(
            'open("executed", "w")\nif ripe:\n    pick()\n'
        )
        (self.repo / "bad.py").write_text("if (\n")
        (self.repo / "notes.go").write_text("pick()\n" * 26)
        for cmd in (
            "init -q",
            "add .",
            "-c user.name=Fixture -c user.email=test@example.org commit -qm init",
        ):
            subprocess.run(["git", *cmd.split()], cwd=self.repo, check=True)
        self.sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, text=True
        ).strip()
        self.req = protocol.request("example/fruit", None, self.sha, True)
        (self.root / "request.json").write_bytes(core.encode(self.req))
        self.pack = dual.prepare(self.req, self.repo, ["fruit.py"])
        self.inputs = []
        for role in dual.ROLES:
            draft = {
                "reader": role,
                "role": role,
                "binding": self.pack["binding"],
                "units": [
                    {
                        "id": 0,
                        "status": "found",
                        "limits": "one file",
                        "searches": ["absent"],
                        "ranges": [{"start": 2, "end": 3, "note": "branch"}],
                    }
                ],
            }
            claim = {
                "refs": [0],
                "subject": "fruit",
                "property": "call",
                "condition": "ripe",
                "value": "pick",
                "polarity": "yes",
                "confidence": "high",
                "limits": "static",
                "challenge": "looked for else",
                "counter": None,
            }
            self.inputs.append(
                [
                    draft,
                    {
                        "seal": inv.digest(dual.find(self.pack, draft)),
                        "claims": [claim],
                        "unresolved": {},
                    },
                ]
            )

    def test_scope(self):
        pack = dual.prepare(self.req, self.repo)
        self.assertEqual(
            pack["parsing"],
            {
                "fruit.py": "parsed",
                "bad.py": "parse failure",
                "notes.go": "unsupported",
            },
        )
        self.assertEqual(len(pack["tasks"]), 4)
        self.assertFalse((self.repo / "executed").exists())
        self.assertTrue(any(s[2] == "If" for s in self.pack["tasks"][0]["syntax"]))
        for path, code in [
            ("a.js", "if(x) go()"),
            ("b.ts", "let n:number=3;"),
            ("f.c", "void f(){return;}"),
        ]:
            self.assertTrue(dual.structures(path, code))

    def test_integrity(self):
        draft, reply = self.inputs[0]
        for bad in (
            dict(draft, units=[]),
            dict(draft, binding="fake"),
            dict(draft, units=draft["units"] * 2),
        ):
            with self.assertRaises(ValueError):
                dual.find(self.pack, bad)
        self.assertEqual(dual.find(self.pack, draft)["searches"], {"absent": 0})
        with self.assertRaises(ValueError):
            dual.compare(self.pack, [self.inputs[0]] * 2)
        with self.assertRaises(ValueError):
            dual.compare(self.pack, [[draft, dict(reply, claims=[])], self.inputs[1]])
        draft["units"][0]["ranges"][0]["start"] = 1
        with self.assertRaises(ValueError):
            dual.compare(self.pack, self.inputs)

    def test_semantics(self):
        c = self.inputs[1][1]["claims"][0]
        for change, signal in [
            ({}, "same tuple"),
            ({"polarity": "no"}, "contradiction"),
            ({"condition": "unripe"}, "condition differs"),
            ({"subject": "other"}, "unmatched"),
            ({"value": "skip"}, "outcome differs"),
        ]:
            c.update(self.inputs[0][1]["claims"][0])
            c.update(change)
            report = dual.compare(self.pack, self.inputs)
            self.assertEqual(report["pairs"][0]["signal"], signal)
        review = {
            "binding": report["binding"],
            "reviewer": "third",
            "decisions": {
                "0/0": {"verdict": "contradiction", "reason": "opposite actions"}
            },
        }
        self.assertIn(
            "decision",
            dual.compare(self.pack, self.inputs, judgments=review)["pairs"][0],
        )
        c["condition"] = "always"
        with self.assertRaises(ValueError):
            dual.compare(self.pack, self.inputs, judgments=review)
        c["counter"] = {"path": "fruit.py", "start": 1, "end": 1, "quote": "invented"}
        with self.assertRaises(ValueError):
            dual.compare(self.pack, self.inputs)

    def test_runtime(self):
        coverage = {
            "commit": self.sha,
            "blobs": {"fruit.py": self.pack["tasks"][0]["blob"]},
            "report": {"files": {"fruit.py": {"executed_lines": [1, 2]}}},
        }
        self.assertEqual(
            dual.compare(self.pack, self.inputs, coverage)["readers"][0][
                "runtime_lines"
            ],
            [[("fruit.py", 2)]],
        )
        for bad in [dict(coverage, commit="wrong"), dict(coverage, blobs={})]:
            with self.assertRaises(ValueError):
                dual.compare(self.pack, self.inputs, bad)

    def test_cli(self):
        def run(op, *args):
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "portal",
                    "qa",
                    op,
                    "--git",
                    self.repo,
                    "--path",
                    "fruit.py",
                    "--out",
                    op,
                    *args,
                ],
                env=dict(os.environ, PYTHONPATH=str(core.BASE)),
                cwd=self.root,
                check=True,
                capture_output=True,
            )
            return core.read(self.root / op)

        self.assertEqual(run("survey"), self.pack)
        for i, (draft, reply) in enumerate(self.inputs):
            (self.root / f"d{i}").write_bytes(core.encode(draft))
            (self.root / f"r{i}").write_bytes(core.encode(reply))
        self.assertEqual(inv.digest(run("seal", "d0")), self.inputs[0][1]["seal"])
        self.assertEqual(
            run("compare", "--reader", "d0", "r0", "--reader", "d1", "r1")["pairs"][0][
                "signal"
            ],
            "same tuple",
        )

    def test_followup(self):
        c = self.inputs[1][1]["claims"][0]
        c["subject"] = "a different name"
        result = dual.compare(self.pack, self.inputs)
        self.assertEqual(result["unquoted"][0]["lines"], [1])
        review = {
            "binding": result["binding"],
            "reviewer": "independent",
            "decisions": {"0/0": {"verdict": "equivalent", "reason": "alias"}},
        }
        self.assertFalse(
            dual.compare(self.pack, self.inputs, judgments=review)["residual"]
        )
        c.update(subject="fruit", polarity="no")
        review["binding"] = dual.compare(self.pack, self.inputs)["binding"]
        self.assertTrue(
            dual.compare(self.pack, self.inputs, judgments=review)["residual"]
        )
