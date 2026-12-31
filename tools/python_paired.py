"""Deduplicate pre-scoring source checks and automatic pairs, retaining per-set scores."""

import argparse
import json
from collections import Counter
from pathlib import Path

from portal.core import read, require
from tools.flow_benchmark import metrics


def paired(folder, prefix):
    inputs = [
        ("python", read(folder / "labels.json")),
        ("reviewed", read(folder / "source-review.json")),
    ]
    result = {}
    for version in ("old", "hold"):
        by_key = {}
        decisions = {}
        pooled = Counter()
        for name, labels in inputs:
            reports = read(Path(f"{prefix}-{name}-{version}.json"))
            require(
                reports.keys() == labels.keys() == inputs[0][1].keys(),
                "Project mismatch",
            )
            group = Counter()
            for k, report in reports.items():
                label = labels[k]
                require(
                    label["commit"] == report["commit"] == inputs[0][1][k]["commit"],
                    "Project revision mismatch",
                )
                pairs = decisions.setdefault(k, {})
                for (*coords, positive), (outcome, _) in zip(
                    label["pairs"], report["results"], strict=True
                ):
                    require(
                        outcome in (("TP", "FN") if positive else ("FP", "TN")),
                        "Label mismatch",
                    )
                    group[outcome] += 1
                    require(
                        pairs.setdefault(tuple(coords), outcome) == outcome,
                        "Inconsistent shared case",
                    )
            by_key[name] = metrics(group)
        projects = {}
        for key, pairs in decisions.items():
            counts = Counter(pairs.values())
            pooled.update(counts)
            projects[key] = metrics(counts)
        result[version] = {**by_key, "unique": metrics(pooled), "projects": projects}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    print(json.dumps(paired(args.folder, args.prefix), indent=2))
