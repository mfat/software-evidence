from unittest import TestCase

from tests import test_phase12


class PythonAPI(TestCase):
    setUp = test_phase12.Independent.setUp
    git = test_phase12.Independent.git
    cli = test_phase12.Independent.cli
    build = test_phase12.Independent.build

    def test_api_candidates(self):
        r = self.build(
            {
                "src/pkg/api.py": '''class Reader:
 async def run(self):
  """Fetch bytes."""
  open('a')
 def _private(self): """No."""
def hidden(): """Internal utility."""
def replaced(): """No."""
replaced = None
def visible(): """Yes."""
def silent(): pass
''',
                "src/pkg/_impl.py": 'def helper(): """Hidden module."""',
                "src/pkg/export.py": '__all__ = names()\ndef helper(): """Dynamic."""',
                "src/pkg/mask.py": 'from other import *\ndef helper(): """No."""',
                "tests/spec.py": 'def helper(): """Skip."""',
            }
        )
        self.assertEqual(
            [e[3] for e in r["graph"]["entries"] if e[0] == "documented API candidate"],
            ["Reader.run", "visible"],
        )

    def test_reexports(self):
        r = self.build(
            {
                "src/pkg/__init__.py": "from .api import save as store",
                "src/pkg/api.py": "from ._impl import write as save",
                "src/pkg/_impl.py": "def write(): open('x')",
                "src/loop/__init__.py": "from .other import store",
                "src/loop/other.py": "from . import store",
                "main.py": """from pkg import store
from loop import store as broken
def main():
 store()
 broken()
def shadow(store):
 store()
""",
            }
        )
        f = {x["name"]: x for x in r["functions"]}
        calls = f["main"]["calls"]
        self.assertEqual(r["functions"][calls[0][2]]["name"], "write")
        self.assertIsNone(calls[1][2])
        self.assertIsNone(f["shadow"]["calls"][0][2])

    def test_forward_protocol(self):
        r = self.build(
            {
                "net.py": """from asyncio import StreamWriter as W
from typing import Optional
def emit(a: "W | None", b: Optional[W], c: "W | int", d: "W()", e: "W"):
 a.write(b'')
 b.write(b'')
 c.write(b'')
 d.write(b'')
 e = replacement()
 e.write(b'')
"""
            }
        )
        self.assertEqual(
            [e[2] for e in r["graph"]["effects"] if e[1] == "net.py"], [4, 5]
        )

    def test_python_only_measurement_and_guard(self):
        from portal import core
        from tools.python_benchmark import evaluate

        self.build(
            {
                "shelf/io.py": """import os
if hasattr(os, 'open'):
 def read_item():
  \"\"\"Read an item.\"\"\"
  open('a')
if hasattr(os, 'other'):
 def repeat(): 'A'
else:
 def repeat(): 'B'
""",
                "store.c": '#include <stdio.h>\nint main(void){fopen("c","r");return 0;}',
            }
        )
        report = core.read(self.report)
        row = evaluate(
            report,
            {
                "commit": report["release"]["commit"],
                "pairs": [
                    ["shelf/io.py", 3, "read_item", "shelf/io.py", 5, "open", True]
                ],
            },
        )
        self.assertEqual(row["only_documented"], 1)
        self.assertEqual(row["operations"], 1)
        self.assertEqual(row["metrics"]["TP"], 1)
        self.assertFalse(
            any(e[3] == "repeat" for e in report["review"]["graph"]["entries"])
        )

    def test_locked_holdout(self):
        import hashlib
        from collections import Counter

        from portal.core import BASE, read
        from tools.flow_benchmark import aggregate, metrics

        root = BASE / "data/phase15"
        for file in ("pins.sha256", "labels.sha256"):
            for line in (root / file).read_text().splitlines():
                digest, name = line.split()
                self.assertEqual(
                    hashlib.sha256((BASE / name).read_bytes()).hexdigest(), digest
                )
        labels = read(root / "labels.json")
        self.assertGreaterEqual(len(labels), 20)
        for tag in ("old", "hold"):
            path = BASE / "evidence" / f"phase15-python-{tag}"
            data = read(path.with_suffix(".json"))
            self.assertEqual(data.keys(), labels.keys())
            self.assertEqual(
                aggregate(data, read(root / f"audit-{tag}.json")),
                read(BASE / "evidence" / f"phase15-python-{tag}-pooled.json"),
            )
            for key, row in data.items():
                self.assertEqual(
                    row["commit"], read(root / "projects" / f"{key}.json")["commit"]
                )
                self.assertEqual(row["commit"], labels[key]["commit"])
                if tag == "hold":
                    self.assertEqual(
                        row["generator"], (root / "generator.txt").read_text().strip()
                    )
                self.assertEqual(
                    row["metrics"], metrics(Counter(i for i, _ in row["results"]))
                )
                for pair, (decision, reason) in zip(
                    labels[key]["pairs"], row["results"], strict=True
                ):
                    self.assertEqual(pair[6], decision in ("TP", "FN"))
                    self.assertEqual(reason == "found", decision in ("TP", "FP"))
