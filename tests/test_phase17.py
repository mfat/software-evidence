import hashlib
from collections import defaultdict
from unittest import TestCase

from portal.core import BASE, read
from tools.compare_python_graphs import summarize


class Comparison(TestCase):
    def test_paired_results(self):
        path = BASE / "data/phase16"
        for line in (path / "labels.sha256").read_text().splitlines():
            digest, name = line.split()
            self.assertEqual(
                hashlib.sha256((BASE / name).read_bytes()).hexdigest(), digest
            )
        labels = read(path / "labels.json")
        kinds = read(path / "kinds.json")
        baseline = read(BASE / "evidence/phase16-python-hold.json")
        report = read(BASE / "evidence/phase17-static.json")
        self.assertEqual(report["projects"].keys(), labels.keys())
        pairs = []
        types = []
        hits = defaultdict(list)
        for key, row in report["projects"].items():
            self.assertEqual(row["commit"], labels[key]["commit"])
            expected = labels[key]["pairs"]
            pairs.extend(expected)
            types.extend(kinds[key])
            observed = row["hits"]
            self.assertEqual(
                observed["phase16"],
                [
                    i
                    for i, (r, _) in enumerate(baseline[key]["results"])
                    if r in ("TP", "FP")
                ],
            )
            self.assertEqual(observed.keys(), report["summary"].keys())
            for mode, indices in observed.items():
                self.assertEqual(
                    indices, sorted(set(indices) & set(range(len(expected))))
                )
                hits[mode].extend(i in indices for i in range(len(expected)))
            merged = set(observed["phase16"])
            for tool in ("libcst", "code2flow", "pyan", "joern"):
                gated = set(observed[tool]) & set(observed["entry"])
                self.assertEqual(gated, set(observed[tool + "_gated"]))
                self.assertEqual(
                    gated | set(observed["phase16"]), set(observed[tool + "_union"])
                )
                merged.update(gated)
            self.assertEqual(sorted(merged), observed["combined"])
        self.assertEqual(len(pairs), 587)
        for mode, vector in hits.items():
            self.assertEqual(summarize(pairs, vector, types), report["summary"][mode])

    def test_control_evidence(self):
        for toolkit in ("qt", "gtk"):
            probe = read(BASE / f"evidence/phase17-{toolkit}.json")
            self.assertFalse(probe["initial"]["hidden"][0])
            self.assertFalse(probe["initial"]["disabled"][1])
            self.assertNotIn("late", probe["initial"])
            self.assertIn("late", probe["after"])
            self.assertIn("late", probe["events"])
        runtime = read(BASE / "evidence/phase17-runtime.json")
        for name, expected in [("approve", "save"), ("cancel", "cancel")]:
            self.assertEqual(runtime[name]["appmap_calls"], ["select", expected])
            self.assertEqual(runtime[name]["file_created"], name == "approve")
        self.assertNotEqual(
            runtime["approve"]["executed_lines"], runtime["cancel"]["executed_lines"]
        )
