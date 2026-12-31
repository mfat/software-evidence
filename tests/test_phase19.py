import ast
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from portal.core import BASE, read, sha
from portal.review_access import declarations
from tests import test_phase12
from tools.flow_benchmark import aggregate
from tools.python_access_benchmark import pooled
from tools.python_external_access import classify
from tools.python_wheel import assess, wheel
from tools.wheel_targets import binding, reconcile


class Replayed(TestCase):
    setUp = test_phase12.Independent.setUp
    git = test_phase12.Independent.git
    cli = test_phase12.Independent.cli
    build = test_phase12.Independent.build

    def test_package(self):
        src = """raise AssertionError("never imported")
def start() -> None:
    open("x")
def library() -> None:
    pass
"""
        review = self.build(
            {
                "src/flower/__init__.py": "",
                "src/flower/core.py": src,
                "build_helper.py": "def compile_all() -> None: pass",
                "setup.cfg": "[options.entry_points]\nconsole_scripts =\n    garden = flower.core:start\n",
                "other.py": "def a():\n import pkg.value as f\ndef b():\n from pkg.value import f\n",
            }
        )
        access = review["facts"]["semantic"]["python_access"]
        levels = {
            review["functions"][int(i)]["name"]: v
            for i, v in access["inferred"].items()
        }
        self.assertEqual(
            levels,
            {"start": "explicit", "library": "layout", "compile_all": "unconfirmed"},
        )
        report = read(self.report)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "test.whl"
            with ZipFile(p, "w") as z:
                z.writestr("flower/core.py", src)
                z.writestr("flower/__init__.py", "")
                z.writestr(
                    "garden-1.dist-info/METADATA",
                    "Metadata-Version: 2.1\nName: garden\nVersion: 1\n",
                )
                z.writestr(
                    "garden-1.dist-info/entry_points.txt",
                    "[console_scripts]\ngarden = flower.core:start\n",
                )
            pin = {"name": "garden", "version": "1", "sha256": sha(p.read_bytes())}
            with patch(
                "importlib.metadata.EntryPoint.load", side_effect=AssertionError
            ):
                data = wheel(p, pin["sha256"], "garden", "1")
                output = assess(report, data)
                self.assertEqual(output["counts"], {"absent": 1, "identical": 2})
                self.assertEqual(output["entry_points"]["agreement"], 1)
                targets = reconcile(report, p, pin)
                self.assertEqual(targets["counts"], {"definition": 1})
                preview = classify(report, data, targets, [])
                self.assertEqual(
                    preview["counts"],
                    {
                        "published registration": 1,
                        "published definition": 1,
                        "unconfirmed": 1,
                    },
                )
                self.assertEqual(preview["strong_inferred_only"], 1)
                library = next(
                    i for i, _, _, name, _ in preview["entries"] if name == "library"
                )
                preview = classify(
                    report, data, targets, [[library, "client", "usage.py", 5, 3]]
                )
                self.assertEqual(preview["counts"]["consumer call"], 1)

            for digest, name, ver in [
                (pin["sha256"], "wrong", "1"),
                (pin["sha256"], "garden", "2"),
                ("0" * 64, "garden", "1"),
            ]:
                with self.assertRaises(ValueError):
                    wheel(p, digest, name, ver)

    def test_conflict(self):
        r = self.build(
            {
                "client.py": "def run(): pass\ndef second(): pass",
                "pyproject.toml": '[project.scripts]\nlaunch="client:run"\n',
                "setup.cfg": "[options.entry_points]\nconsole_scripts =\n    launch=client:second\n",
            }
        )
        rows = r["facts"]["semantic"]["python_access"]["registrations"]
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0][3])


class Static(TestCase):
    def test_literal_only(self):
        src = b"from setuptools import setup\nsetup(entry_points={'console_scripts':['go = client:run']},py_modules=['client'])"
        self.assertEqual(
            declarations("setup.py", src),
            ({("console_scripts", "go", "client", "run")}, {"client"}),
        )
        for bad in (
            src.replace(b"setup(entry", b"setup=unknown\nsetup(entry"),
            b"from setuptools import setup\nsetup(entry_points=untrusted())",
        ):
            self.assertFalse(declarations("setup.py", bad)[0])
        self.assertFalse(
            declarations(
                "setup.cfg", b"[options.entry_points]\nconsole_scripts=go = arbitrary()"
            )[0]
        )

    def test_ambiguity(self):
        for text in (
            "def run(): pass\nrun=something",
            "from any import run\ndef run(): pass",
            "def run(): pass\ndef run(): pass",
        ):
            self.assertIsNone(binding(ast.parse(text).body, "run"))

    def test_holdout(self):
        root = BASE / "data/phase19"
        for name in ("pins", "labels"):
            for row in (root / (name + ".sha256")).read_text().splitlines():
                digest, path = row.split()
                self.assertEqual(sha((BASE / path).read_bytes()), digest)
        old = {
            read(p)["repo"].lower()
            for p in (BASE / "data").glob("phase*/projects/*.json")
            if p.parent.parent != root
        }
        pins = {p.stem: read(p) for p in (root / "projects").glob("*.json")}
        names = {p["repo"].lower() for p in pins.values()}
        self.assertEqual(len(names), 20)
        self.assertFalse(names & old)

        def report(name):
            return read(BASE / "evidence" / ("phase19-" + name + ".json"))

        scores = report("access")
        rows = report("python-hold")
        self.assertEqual(aggregate(rows, read(root / "audit.json")), report("audited"))
        self.assertEqual(pooled(scores["projects"]), scores["pooled"])
        self.assertEqual(rows.keys(), pins.keys())
        wheels = read(root / "wheels.json")
        targets = report("targets")
        for key, pin in pins.items():
            r = scores["projects"][key]
            self.assertEqual(r["commit"], pin["commit"])
            self.assertEqual(
                r["generator"], (root / "generator.txt").read_text().strip()
            )
            self.assertEqual(targets[key]["wheel"], wheels[key]["sha256"])
            self.assertEqual(len(r["inferred"]), sum(r["counts"].values()))
            self.assertLessEqual(r["after_inferred_filter"], rows[key]["covered"])
