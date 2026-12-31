from importlib.util import find_spec
from unittest import TestCase, skipUnless

from portal import review_scan
from tests import test_phase12


class PythonFlows(TestCase):
    setUp = test_phase12.Independent.setUp
    git = test_phase12.Independent.git
    cli = test_phase12.Independent.cli
    build = test_phase12.Independent.build

    @skipUnless(find_spec("jedi"), "optional inference")
    def test_factory(self):
        r = self.build(
            {
                "storage.py": """class Root:
 def save(self): open('x')
class Backend(Root): pass
class Other(Root):
 def save(self): open('y')
def create(): return Backend()
def alt(): return Other()
def choose(x): return Backend() if x else Other()
""",
                "main.py": """from storage import create,choose,alt
from fastapi import Depends
def injected(x=Depends(create)): x.save()
def direct(): alt().save()
def local():
 x=create()
 x.save()
def ambiguous():
 x=choose(True)
 x.save()
def conflict():
 x=create()
 x=alt()
 x.save()
def shadow(create): create().save()
""",
            }
        )
        f = r["functions"]
        links = {
            (f[i]["name"], f[f[i]["calls"][j][2]]["name"])
            for i, j, rule in r["facts"]["semantic"]["edges"]
            if rule == "Jedi factory"
        }
        self.assertEqual(
            links,
            {
                ("injected", "Root.save"),
                ("direct", "Other.save"),
                ("local", "Root.save"),
            },
            r["facts"]["semantic"]["jedi"],
        )

    def test_handlers(self):
        r = self.build(
            {
                "tasks.py": """from celery import shared_task as register
from flask import Flask
from django.views import View as Parent
app=Flask(__name__)
@app.before_request
def check(): pass
@register
def task(): pass
class Mid(Parent): pass
class Page(Mid):
 def get(self): pass
class Pretend:
 def get(self): pass
@unknown.task
def ignore(): pass
"""
            }
        )
        entries = {e[3] for e in r["graph"]["entries"] if e[1] == "tasks.py"}
        self.assertEqual(entries, {"task", "check", "Page.get"})
        self.assertFalse(
            review_scan._parse(
                "a.py",
                b"from celery import shared_task as task\ntask=other\n@task\ndef fake(): pass",
            ).roots
        )

    def test_metadata(self):
        r = self.build(
            {
                "a.py": """import os as system
from os.path import isfile as exists
def check(p):
 system.stat(p)
 exists(p)
def ignore(system,p):
 system.stat(p)
 custom.isfile(p)
"""
            }
        )
        self.assertEqual(
            [e[2] for e in r["graph"]["effects"] if e[1] == "a.py"], [4, 5]
        )

    def test_depends_entry(self):
        r = self.build(
            {
                "views.py": """from fastapi import Depends as Use, FastAPI
app=FastAPI()
def make(): open('x')
def other(): pass
@app.get('/')
def view(dep=Use(make)): pass
def hidden(dep=Use(other)): pass
"""
            }
        )
        self.assertEqual(
            [e[3] for e in r["graph"]["entries"] if e[0] == "FastAPI provider"],
            ["make"],
        )

    def test_blind_reference(self):
        import ast

        from tools.python_reference import module_cases

        tree = ast.parse("""import os as fs
def get(path): return fs.stat(path)
def caller(p): return get(p)
def shadow(fs, p): return fs.stat(p)
""")
        rows = list(module_cases("library.py", tree))
        self.assertEqual(
            [(r[0][2], r[1], r[2]) for r in rows],
            [("get", "os.stat", None), ("caller", "os.stat", 3)],
        )

    def test_queue(self):
        import hashlib

        from portal.core import BASE, read
        from tools.python_pair_review import queue, validate

        root = BASE / "data/phase16"
        for file in ("pins.sha256", "labels.sha256"):
            for line in (root / file).read_text().splitlines():
                digest, name = line.split()
                self.assertEqual(
                    hashlib.sha256((BASE / name).read_bytes()).hexdigest(), digest
                )
        labels = read(root / "labels.json")
        self.assertEqual(len(labels), 20)
        self.assertEqual(
            sum(sum(p[6] for p in v["pairs"]) for v in labels.values()), 500
        )
        tasks = queue(labels, root / "projects")
        self.assertEqual(len(tasks), 587)
        with self.assertRaises(ValueError):
            validate(tasks, tasks)
        key = next(iter(tasks))
        row = {key: tasks[key]}
        done = {
            key: dict(
                tasks[key],
                reviewer="reviewer",
                reason="visible call",
                decision="reachable",
            )
        }
        validate(row, done)
        done[key]["operation"] = "changed"
        with self.assertRaises(ValueError):
            validate(row, done)

    def test_unknown_argument(self):
        import ast

        from portal import review_values

        rows, _, _ = review_values.analyze(
            ast.parse("open(**kwargs)\nsubprocess.run()")
        )
        self.assertEqual([(x[3], x[4]) for x in rows], [("unresolved", [])] * 2)

    def test_scored_holdout(self):
        from collections import Counter

        from portal.core import BASE, read
        from tools.flow_benchmark import aggregate, metrics

        root = BASE / "data/phase16"
        labels = read(root / "labels.json")
        for tag in ("old", "hold"):
            name = f"phase16-python-{tag}"
            records = read(BASE / "evidence" / (name + ".json"))
            self.assertEqual(records.keys(), labels.keys())
            self.assertEqual(
                aggregate(records, read(root / f"audit-{tag}.json")),
                read(BASE / "evidence" / (name + "-pooled.json")),
            )
            for key, row in records.items():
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
