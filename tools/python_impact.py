"""Attribute Python metric changes to common sites, new sites and entry classes."""

import argparse
import json
from collections import Counter
from pathlib import Path

from portal.core import read, require

from .benchmark import operations, project_ids
from .python_benchmark import changes


def project(old, new):
    require(
        old["project"] == new["project"]
        and old["release"]["commit"] == new["release"]["commit"],
        "Pin mismatch",
    )
    row = changes(old, new)
    before, after = operations(old), operations(new)
    row["added_covered"] = sum(
        after[k] for k in after.keys() - before.keys() if k[0].endswith(".py")
    )
    row["removed_covered"] = sum(
        before[k] for k in before.keys() - after.keys() if k[0].endswith(".py")
    )
    review = new["review"]
    graph = review["graph"]
    entries = graph["entries"]
    covered = Counter()
    for e, roots in zip(graph["effects"], graph["reverse"], strict=True):
        if not e[1].endswith(".py") or not roots:
            continue
        for kind in sorted({entries[j][0] for j in roots}):
            covered[kind] += 1
    row["reachable_by_kind"] = dict(sorted(covered.items()))
    row["jedi"] = review["facts"]["semantic"]["jedi"]
    row["entries"] = dict(
        sorted(Counter(e[0] for e in entries if e[1].endswith(".py")).items())
    )
    row["links"] = []
    fn = review["functions"]
    for i, j, rule in review["facts"]["semantic"]["edges"]:
        if rule == "Jedi factory":
            line, name, dest = fn[i]["calls"][j]
            row["links"].append(
                [
                    fn[i]["path"],
                    line,
                    name,
                    fn[dest]["path"],
                    fn[dest]["line"],
                    fn[dest]["name"],
                ]
            )
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            {
                k: project(
                    read(args.old / k / "report.json"),
                    read(args.new / k / "report.json"),
                )
                for k in project_ids(args.old, args.new)
            },
            indent=2,
        )
    )
