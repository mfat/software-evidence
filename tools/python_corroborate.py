"""Optional Pyan3 check of local Python calls on replayed sites. Never creates links."""

import argparse
import ast
import hashlib
import json
import logging
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path

from portal.core import read, require
from portal.inventory_git import _git, _oid
from tools.benchmark import project_ids


def edges(text):
    from pyan.analyzer import CallGraphVisitor

    graph = CallGraphVisitor.from_sources([(text, "unit")])
    return {
        (a.ast_node.lineno, b.ast_node.lineno)
        for a, items in graph.uses_edges.items()
        for b in items
        if a.defined
        and b.defined
        and all(
            isinstance(n.ast_node, (ast.FunctionDef, ast.AsyncFunctionDef))
            for n in (a, b)
        )
    }


def candidates(functions):
    counts = Counter((f["path"], f["line"]) for f in functions)
    by_file = defaultdict(list)
    for i, fn in enumerate(functions):
        p = fn["path"]
        if not p.endswith(".py") or counts[p, fn["line"]] != 1:
            continue
        for j, (_, symbol, dest) in enumerate(fn["calls"]):
            if dest is None:
                continue
            target = functions[dest]
            if target["path"] != p or counts[p, target["line"]] != 1:
                continue
            # Only direct calls and calls on the caller's own class.
            owner = fn["name"].rpartition(".")[0]
            if symbol.startswith(("self.", "cls.")) and owner:
                symbol = owner + "." + symbol.split(".", 1)[1]
            elif "." in symbol:
                continue
            if symbol == target["name"]:
                by_file[p].append((i, j, fn["line"], target["line"]))
    return by_file


def check(task):
    root, commit, p, digest, rows = task
    raw = _git(root, "cat-file", "blob", _oid(commit) + ":" + p)
    require(hashlib.sha256(raw).hexdigest() == digest, "Source mismatch")
    if len(raw) > 250000:
        return [], "size limit"
    try:
        links = edges(raw.decode("utf-8-sig"))
    except Exception as exc:  # noqa: BLE001 - record provider failures
        return [], type(exc).__name__
    return [[i, j] for i, j, a, b in rows if (a, b) in links], None


def project(report, root, pool):
    release = report["release"]
    files = {f["path"]: f["sha256"] for f in release["files"]}
    rows = candidates(report["review"]["functions"])
    tasks = [(root, release["commit"], p, files[p], v) for p, v in sorted(rows.items())]
    errors = {}
    hits = []
    for task, (found, error) in zip(tasks, pool.map(check, tasks), strict=True):
        if error:
            errors[task[2]] = error
        hits.extend(found)
    return {
        "commit": release["commit"],
        "generator": report["generator"]["sha256"],
        "files": len(tasks),
        "eligible": sum(map(len, rows.values())),
        "corroborated": len(hits),
        "errors": errors,
        "links": sorted(hits),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("clones", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    require(version("pyan3") == "2.10.0", "Install pyan3==2.10.0")
    logging.disable(logging.CRITICAL)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        print(
            json.dumps(
                {
                    k: project(
                        read(args.site / k / "report.json"), args.clones / k, pool
                    )
                    for k in project_ids(args.site)
                },
                indent=1,
            )
        )
