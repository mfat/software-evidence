"""Score normalized provider reachability at pinned coordinates without importing provider code."""

import argparse
import json
from collections import Counter
from pathlib import Path

from portal.core import read, require
from tools.flow_benchmark import metrics


def compare(labels, export):
    require(export.get("mode") in ("supplied", "discovered"), "Specify entry mode")
    require(
        all(
            isinstance(export.get(k), str) and export[k].strip()
            for k in ("provider", "version")
        ),
        "Missing tool identity",
    )
    rows = export["projects"]
    require(rows.keys() == labels.keys(), "Incomplete project list")
    totals = Counter()
    projects = {}
    for key, label in sorted(labels.items()):
        row = rows[key]
        require(row["commit"] == label["commit"], "Wrong provider revision")
        require(row.get("complete") is True, "Missing or incomplete export")
        matches = set()
        for item in row["paths"]:
            require(
                type(item) is list
                and len(item) == 6
                and all(isinstance(item[i], str) and item[i] for i in (0, 2, 3, 5))
                and all(type(item[i]) is int and item[i] > 0 for i in (1, 4)),
                "Invalid coordinates",
            )
            matches.add(tuple(item))
        counts = Counter()
        for *coords, expected in label["pairs"]:
            hit = tuple(coords) in matches
            counts[("T" if hit == expected else "F") + ("P" if hit else "N")] += 1
        totals.update(counts)
        projects[key] = metrics(counts)
    return {
        "provider": export["provider"],
        "version": export["version"],
        "mode": export["mode"],
        "pooled": metrics(totals),
        "projects": projects,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("export", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(read(args.labels), read(args.export)), indent=2))
