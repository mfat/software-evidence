"""Reconcile published module:attribute targets to exact source definitions after replay.

The wheel supplies the target, so these are lookups, never independent predictions.
"""

import argparse
import ast
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from portal.core import read, require, sha
from tools.python_wheel import wheel

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def binding(body, name):
    matches = []
    for node in body:
        if isinstance(node, (*FUNCTION, ast.ClassDef)):
            if node.name == name:
                matches.append(node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if any(
                a.name == "*" or (a.asname or a.name.partition(".")[0]) == name
                for a in node.names
            ):
                return None
        elif any(
            isinstance(n, ast.Name)
            and n.id == name
            and isinstance(n.ctx, (ast.Store, ast.Del))
            for n in ast.walk(node)
        ):
            return None
    return matches[0] if len(matches) == 1 else None


def reconcile(report, path, pin):
    modules, entries, skipped = wheel(path, pin["sha256"], pin["name"], pin["version"])
    files = {f["path"]: f["sha256"] for f in report["release"]["files"]}
    defs = defaultdict(list)
    review = report["review"]
    for i, f in enumerate(review["functions"]):
        defs[f["path"], f["name"], f["line"]].append(i)
    results = []
    parsed = {}
    with ZipFile(path) as z:

        def resolve(module, attr):
            stem = module.replace(".", "/")
            options = {stem + ".py", stem + "/__init__.py"} & modules.keys()
            if len(options) != 1:
                return "missing or ambiguous module", None
            file = next(iter(options))
            sources = [
                p for p in (file, "src/" + file) if files.get(p) == modules[file]
            ]
            if len(sources) != 1 or file not in z.namelist():
                return "no unique identical source", None
            if file not in parsed:
                raw = z.read(file)
                require(sha(raw) == modules[file], "Wheel changed")
                try:
                    parsed[file] = ast.parse(raw)
                except (ValueError, SyntaxError, RecursionError):
                    parsed[file] = None
            node = parsed[file]
            for part in attr.split("."):
                if not isinstance(node, (ast.Module, ast.ClassDef)):
                    return "unresolved", None
                node = binding(node.body, part)
            if isinstance(node, ast.ClassDef):
                return "class declaration", None
            if not isinstance(node, FUNCTION):
                return "unresolved", None
            hits = defs[sources[0], attr, node.lineno]
            if len(hits) != 1:
                return "not indexed uniquely", None
            return "definition", hits[0]

        for group, name, module, attr in sorted(entries):
            result, i = resolve(module, attr)
            results.append([group, name, module, attr, result, i])
    return {
        "commit": report["release"]["commit"],
        "generator": report["generator"]["sha256"],
        "wheel": pin["sha256"],
        "omitted": skipped,
        "counts": dict(sorted(Counter(r[4] for r in results).items())),
        "targets": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("site", "pins", "wheels"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            {
                k: reconcile(
                    read(args.site / k / "report.json"),
                    args.wheels / pin["filename"],
                    pin,
                )
                for k, pin in read(args.pins).items()
            },
            indent=1,
        )
    )
