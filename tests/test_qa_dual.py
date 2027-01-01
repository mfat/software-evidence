import importlib.util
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

# The publication build runs the suite without the optional parsers. The portability job installs them.
PARSERS = all(
    importlib.util.find_spec(name)
    for name in ("tree_sitter", "tree_sitter_javascript", "tree_sitter_typescript", "tree_sitter_c")
)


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

    def _repo(self, name, files):
        repo = self.root / name
        repo.mkdir()
        for path, text in files.items():
            (repo / path).write_text(text)
        for cmd in (
            "init -q",
            "add .",
            "-c user.name=Fixture -c user.email=test@example.org commit -qm init",
        ):
            subprocess.run(["git", *cmd.split()], cwd=repo, check=True)
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo, text=True
        ).strip()
        return repo, protocol.request("example/" + name, None, sha, True)

    def test_sensitive_flag_needs_a_hint_on_a_cited_line(self):
        repo, req = self._repo(
            "calls",
            {"job.py": "import subprocess\nsubprocess.run(['true'])\n\n\ndef calm():\n    return 1\n"},
        )
        pack = dual.prepare(req, repo, ["job.py"])
        self.assertTrue(any(h[0] == 2 and h[2] in dual.SENSITIVE for h in pack["tasks"][0]["hits"]))

        def flags(start, end):
            inputs = []
            for role in dual.ROLES:
                draft = {"reader": role, "role": role, "binding": pack["binding"], "units": [
                    {"id": 0, "status": "found", "limits": "one file", "searches": [],
                     "ranges": [{"start": start, "end": end, "note": "lines"}]}]}
                claim = dict(self.inputs[0][1]["claims"][0])
                inputs.append([draft, {"seal": inv.digest(dual.find(pack, draft)), "claims": [claim],
                                       "unresolved": {}}])
            return [row[3] for row in dual.compare(pack, inputs)["queue"] if row[1] == "claim"]

        # Positive: the cited lines include the process call.
        self.assertEqual(flags(2, 2), [["sensitive candidate"]] * 2)
        # Lookalike: same window, but the claim cites other lines.
        self.assertEqual(flags(5, 6), [])

    def test_missing_parser_is_reported_and_windows_stay_assignable(self):
        import sys
        from unittest import mock

        repo, req = self._repo("script", {"index.js": "if (x) go()\n"})
        with mock.patch.dict(sys.modules, {"tree_sitter": None}):
            pack = dual.prepare(req, repo, ["index.js"])
        self.assertEqual(pack["parsing"], {"index.js": "parser not installed"})
        self.assertEqual([t["syntax"] for t in pack["tasks"]], [[]])
        if PARSERS:
            self.assertEqual(dual.prepare(req, repo, ["index.js"])["parsing"], {"index.js": "parsed"})

    def test_reader_order_is_explained(self):
        with self.assertRaisesRegex(ValueError, "forward reader first"):
            dual.compare(self.pack, self.inputs[::-1])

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
        if not PARSERS:
            self.assertEqual(dual.prepare(self.req, self.repo, ["notes.go"])["parsing"], {"notes.go": "unsupported"})
            return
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

class CrossRecords(unittest.TestCase):
    """The stored cross-model runs agree with their scoring files. No Git or inference needed."""

    def test_stored_totals_follow_from_the_scoring_files(self):
        from tools.dual_trial import DATA
        from tools import score_cross

        blind = core.read(DATA / "audit.json")
        results = core.read(score_cross.CROSS / "results.json")
        self.assertEqual(set(results), set(score_cross.RUNS))
        for run in score_cross.RUNS:
            audit = core.read(score_cross.CROSS / run / "audit.json")
            reader = core.read(score_cross.CROSS / run / "reverse.json")
            self.assertEqual(audit.keys(), blind.keys())
            alone = pooled = false = unflagged = 0
            for name, row in audit.items():
                claims = reader[name]["claims"]
                for old, idx in zip(blind[name]["matches"], row["matches"], strict=True):
                    self.assertTrue(idx is None or 0 <= idx < len(claims))
                    alone += idx is not None
                    pooled += old[0] is not None or idx is not None
                false += len(row["flagged_false"])
                unflagged += sum(claims[i]["counter"] is None for i in row["flagged_false"])
                # Stored reader files carry no source text.
                self.assertTrue(all(c["counter"] is None or set(c["counter"]) == {"path", "start", "end"}
                                    for c in claims))
            totals = results[run]["totals"]
            self.assertEqual((totals["cross_reverse"], totals["pooled_cross"], totals["cross_judged_false"],
                              totals["cross_overclaims"]), (alone, pooled, false, unflagged))
        # Negative control: the guided run changed two of the scorer's credits and says so.
        guided = core.read(score_cross.CROSS / "guided" / "audit.json")
        changed = [n for n, r in guided.items() if r["matches"] != r["auditor_matches"]]
        self.assertEqual(sorted(changed), ["decamelize", "run-parallel"])
        self.assertTrue(all("Operator re-read" in guided[n]["notes"] for n in changed))
