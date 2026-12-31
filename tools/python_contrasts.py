"""Generate pre-scoring labels, including same-module competing operations."""

import argparse
import ast
import json
import subprocess
from collections import defaultdict
from pathlib import Path

from tools.python_reference import FUNCTION, body_calls, inventory, rank, select


def contrasts(root, commit, cases):
    by_file = defaultdict(list)
    for row, (api, via) in cases:
        if via is None:
            by_file[row[0]].append(row)
    result = set()
    for path, rows in by_file.items():
        starts = defaultdict(list)
        for row in rows:
            starts[row[:3]].append(row)
        if len(starts) < 2:
            continue
        tree = ast.parse(
            subprocess.check_output(
                ["git", "cat-file", "blob", commit + ":" + path], cwd=root
            )
        )
        by_line = {n.lineno: n for n in ast.walk(tree) if isinstance(n, FUNCTION)}
        for start, direct in starts.items():
            fn = by_line[start[1]]
            if len(list(body_calls(fn))) != len(direct) or fn.decorator_list:
                continue
            for other in rows:
                if other[:3] == start or any(r[3:6] == other[3:6] for r in direct):
                    continue
                pair = (*start, *other[3:6], False)
                result.add((not any(r[5] == other[5] for r in direct), pair))
    return [list(p) for _, p in sorted(result, key=lambda x: (x[0], rank(x[1])))[:10]]


def generate(registry, clones):
    pins = {p.stem: json.loads(p.read_bytes()) for p in sorted(registry.glob("*.json"))}
    controls = defaultdict(list)
    groups = {
        k: inventory(clones / k, p["commit"], controls[k]) for k, p in pins.items()
    }
    count = min(500, sum(map(len, groups.values())))
    selected = select(groups, count)
    labels = {}
    for k, items in selected.items():
        positive = [list(row) for row, _ in items]
        easy = [
            start + row[3:6] + [False]
            for start, row in zip(sorted(controls[k], key=rank)[:5], positive * 5)
        ]
        commit = pins[k]["commit"]
        hard = contrasts(clones / k, commit, groups[k])
        labels[k] = {
            "commit": commit,
            "pairs": positive + easy + hard,
            "evidence": [list(e) for _, e in items],
            "competing": len(hard),
        }
    return labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    parser.add_argument("clones", type=Path)
    args = parser.parse_args()
    print(json.dumps(generate(args.registry, args.clones), indent=1))
