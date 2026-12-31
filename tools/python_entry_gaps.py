"""Classify entry exclusions at frozen positive coordinates, independent of site matches."""

import argparse
import ast
import json
import subprocess
from collections import Counter
from pathlib import Path

from portal.core import read
from portal.review_scope import FIRST, classify


def reason(path, line, tree):
    if classify(path) != FIRST:
        return "outside first party"
    parts = path[:-3].split("/")
    if any(not p.isidentifier() for p in parts):
        return "non-importable path"
    if any(p.startswith("_") for p in parts):
        return "package initializer" if parts[-1] == "__init__" else "private module"
    if any(isinstance(n, ast.Name) and n.id == "__all__" for n in ast.walk(tree)):
        return "explicit export policy"
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno == line:
            doc = ast.get_docstring(n)
            if doc:
                return "documented but excluded"
            return (
                "undocumented with return annotation"
                if n.returns
                else "undocumented without return annotation"
            )
    return "definition unavailable"


def classify_pairs(clones, labels, report):
    counts = Counter()
    rows = {}
    for key, data in labels.items():
        project = report["projects"][key]
        assert data["commit"] == project["commit"]
        accepted = set(project["hits"]["entry"])
        cache = {}
        rows[key] = {}
        for i, (p, line, *_, positive) in enumerate(data["pairs"]):
            if not positive or i in accepted:
                continue
            if p not in cache:
                cache[p] = ast.parse(
                    subprocess.check_output(
                        ["git", "cat-file", "blob", data["commit"] + ":" + p],
                        cwd=clones / key,
                    )
                )
            label = reason(p, line, cache[p])
            counts[label] += 1
            rows[key][str(i)] = label
    return {"counts": dict(sorted(counts.items())), "pairs": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            classify_pairs(
                args.clones,
                read(Path("data/phase16/labels.json")),
                read(Path("evidence/phase17-static.json")),
            ),
            indent=2,
        )
    )
