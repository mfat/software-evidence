import hashlib
from importlib.util import find_spec
from unittest import TestCase, skipUnless
from unittest.mock import patch

from portal import py_inventory, review_cst, review_scan
from portal.core import BASE, read
from tests import test_phase12
from tools.python_corroborate import candidates, edges
from tools.python_external import compare


class PythonEntries(TestCase):
    setUp = test_phase12.Independent.setUp
    git = test_phase12.Independent.git
    cli = test_phase12.Independent.cli
    build = test_phase12.Independent.build

    def test_public_replay(self):
        review = self.build(
            {
                "fresh.py": """import atexit as hooks
import signal
import os
from logging import Handler
from django.dispatch import receiver
from quart import Quart
app=Quart(__name__)
@app.before_serving
def boot(): pass
@receiver(event)
def changed(): pass
class Sink(Handler):
 def emit(self, record): pass
class Fake:
 def emit(self, record): pass
def stop(): pass
def interrupt(*args): pass
hooks.register(stop)
signal.signal(signal.SIGINT,interrupt)
def identify(value: str) -> int: return os.getpid()
def mixed(value) -> int: return 0
def _helper() -> int: return 0
def setup():
 hooks.register(clean)
def clean(): pass
raise RuntimeError('never execute')
""",
                "_internal.py": "def hidden() -> int: return 1",
                "api.py": "__all__=[]\ndef omit() -> int: return 0",
            }
        )
        hits = {(e[0], e[3]) for e in review["graph"]["entries"]}
        for kind, name in [
            ("typed API candidate", "identify"),
            ("Quart decorator", "boot"),
            ("Django decorator", "changed"),
            ("framework override", "Sink.emit"),
            ("registered callback", "stop"),
            ("registered callback", "interrupt"),
            ("scheduled callback", "clean"),
        ]:
            self.assertIn((kind, name), hits)
        self.assertFalse(
            {"hidden", "_helper", "Fake.emit", "omit", "mixed"} & {k for _, k in hits}
        )

    def test_shadow(self):
        unit = review_scan._parse(
            "code.py",
            b"from signal import signal as add\nadd=unknown\ndef task(): pass\nadd(1,task)",
        )
        self.assertFalse(unit.roots)


class Providers(TestCase):
    @skipUnless(review_cst.available(), "optional LibCST")
    def test_qualified(self):
        rows = py_inventory.scan(
            "code.py",
            """import os as system
from asyncio import create_task as start
def live():
 s='é'; system.getpid()
 start(work())
def fake(system, start):
 system.getpid()
 start(work())
""",
        )
        self.assertEqual(
            [(r["symbol"], r["function"]) for r in rows],
            [("os.getpid", "live"), ("asyncio.create_task", "live")],
        )
        self.assertEqual(rows[0]["column"], 9)

    def test_missing(self):
        with patch.object(review_cst, "available", return_value=False):
            rows = py_inventory.scan(
                "code.py", "import os\nos.getpid()\nos.stat('f')\n"
            )
        self.assertEqual([r["symbol"] for r in rows], ["os.stat"])

    @skipUnless(find_spec("pyan"), "optional Pyan3")
    def test_corroboration(self):
        links = edges("def save(): pass\ndef run(): save()\ndef ref(): return save")
        self.assertIn((2, 1), links)
        f = [
            {"name": n, "path": "m.py", "line": i, "calls": []}
            for i, n in enumerate(["save", "run", "ref", "other"], 1)
        ]
        f[1]["calls"] = [[2, "save", 0]]
        f[3]["calls"] = [[4, "save", None], [4, "widget.save", 0]]
        self.assertEqual(candidates(f), {"m.py": [(1, 0, 2, 1)]})

    def test_provider(self):
        coords = ["m.py", 1, "work", "m.py", 2, "open"]
        labels = {
            "x": {
                "commit": "abc",
                "pairs": [coords + [True], coords[:4] + [4, "open", False]],
            }
        }
        row = {"commit": "abc", "complete": True, "paths": [coords]}
        export = {
            "provider": "test",
            "version": "1",
            "mode": "discovered",
            "projects": {"x": row},
        }
        self.assertEqual(compare(labels, export)["pooled"]["TN"], 1)
        row["complete"] = False
        with self.assertRaises(ValueError):
            compare(labels, export)
        row.update(complete=True, commit="def")
        with self.assertRaises(ValueError):
            compare(labels, export)


class Frozen(TestCase):
    def test_cases(self):
        root = BASE / "data/phase18"
        for name in ("pins", "labels"):
            for line in (root / (name + ".sha256")).read_text().splitlines():
                digest, path = line.split()
                self.assertEqual(
                    hashlib.sha256((BASE / path).read_bytes()).hexdigest(), digest
                )
        old = {
            read(p)["repo"].lower()
            for p in (BASE / "data").glob("phase*/projects/*.json")
            if p.parent.parent != root
        }
        pins = {p.stem: read(p) for p in (root / "projects").glob("*.json")}
        repos = {p["repo"].lower() for p in pins.values()}
        self.assertEqual(len(repos), 20)
        self.assertFalse(old & repos)
        labels = read(root / "labels.json")
        self.assertEqual(labels.keys(), pins.keys())
        self.assertEqual(
            sum(sum(row[-1] for row in d["pairs"]) for d in labels.values()), 500
        )
        self.assertEqual(sum(d["competing"] for d in labels.values()), 47)
        gaps = read(BASE / "evidence/phase18-exclusions.json")
        prior = read(BASE / "data/phase16/labels.json")
        hits = read(BASE / "evidence/phase17-static.json")["projects"]
        for key, d in prior.items():
            missing = {
                str(i)
                for i, r in enumerate(d["pairs"])
                if r[-1] and i not in hits[key]["hits"]["entry"]
            }
            self.assertEqual(missing, gaps["pairs"][key].keys())

    def test_paired_evidence(self):
        from collections import Counter

        from tools.flow_benchmark import aggregate, metrics
        from tools.python_paired import paired

        root = BASE / "data/phase18"
        prefix = BASE / "evidence/phase18"

        def report(name):
            return read(prefix.with_name("phase18-" + name + ".json"))

        before = report("python-old")
        after = report("python-hold")
        labels = read(root / "labels.json")
        entries = report("entries")
        corroboration = report("pyan")
        for key, row in after.items():
            self.assertEqual(
                row["generator"], (root / "generator.txt").read_text().strip()
            )
            self.assertEqual(row["commit"], labels[key]["commit"])
            self.assertEqual(len(row["results"]), len(labels[key]["pairs"]))
            for sample in (row, before[key]):
                self.assertEqual(
                    metrics(Counter(x[0] for x in sample["results"])), sample["metrics"]
                )
            self.assertEqual(entries[key]["all"]["metrics"], row["metrics"])
            self.assertEqual(entries[key]["all"]["covered"], row["covered"])
            side = corroboration[key]
            self.assertEqual(
                (side["commit"], side["generator"]), (row["commit"], row["generator"])
            )
            self.assertEqual(
                len({tuple(p) for p in side["links"]}), side["corroborated"]
            )
            self.assertLessEqual(side["corroborated"], side["eligible"])
        self.assertEqual(paired(root, prefix), report("paired"))
        self.assertEqual(aggregate(after, read(root / "audit.json")), report("audited"))
