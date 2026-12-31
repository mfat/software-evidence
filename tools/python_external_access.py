"""Attach optional publication and consumer evidence to replayed Python entry points."""

import argparse
import json
from collections import Counter
from pathlib import Path

from portal.core import read, require
from portal.review_access import INFERRED
from tools.benchmark import project_ids
from tools.flow_benchmark import score
from tools.python_consumers import scan
from tools.python_wheel import assess, wheel
from tools.wheel_targets import reconcile


def classify(report, artifact, targets, consumers):
    access = assess(report, artifact)
    review = report["review"]
    graph = review["graph"]
    registered = {i for *_, i in targets["targets"] if i is not None}
    used = {row[0] for row in consumers}
    entries = []
    for key, status in access["inferred"].items():
        i = int(key)
        fn = review["functions"][i]
        level = "unconfirmed"
        if status == "identical":
            level = "published definition"
            if i in registered:
                level = "published registration"
            if i in used:
                level = (
                    "consumer call"
                    if i not in registered
                    else "registration and consumer"
                )
        entries.append([i, fn["path"], fn["line"], fn["name"], level])
    confirmed = registered | used
    strong = {
        j
        for j, (kind, _, _, _, i) in enumerate(graph["entries"])
        if kind in INFERRED and i in confirmed
    }
    filtered = {
        j
        for j, (kind, _, _, _, i) in enumerate(graph["entries"])
        if kind not in INFERRED or i in confirmed
    }
    return {
        "commit": access["commit"],
        "generator": access["generator"],
        "wheel": targets["wheel"],
        "counts": dict(sorted(Counter(r[-1] for r in entries).items())),
        "entries": sorted(entries),
        "registration_evidence": targets["targets"],
        "consumer_evidence": consumers,
        "strong_inferred_only": sum(
            bool(strong.intersection(refs))
            for refs, e in zip(graph["reverse"], graph["effects"], strict=True)
            if e[1].endswith(".py")
        ),
        "retained": sorted(filtered),
    }


def measure(report, rows, labels):
    graph = report["review"]["graph"]
    retained = set(rows["retained"])
    reduced = {k: v for k, v in graph.items() if k != "scope"}
    reduced["reverse"] = [
        [j for j in refs if j in retained] for refs in graph["reverse"]
    ]
    result = score(
        {"review": dict(report["review"], graph=reduced), "release": report["release"]},
        labels,
    )
    return {
        "commit": rows["commit"],
        "counts": rows["counts"],
        "strong_inferred_only": rows["strong_inferred_only"],
        "filtered_paths": result["metrics"],
        "covered": sum(
            bool(refs)
            for refs, e in zip(reduced["reverse"], graph["effects"], strict=True)
            if e[1].endswith(".py")
        ),
        "first_party_covered": len(
            {
                k
                for j, k in graph["scope"]["first"]
                if j in retained and graph["effects"][k][1].endswith(".py")
            }
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("site", "pins", "wheels"):
        parser.add_argument(key, type=Path)
    parser.add_argument(
        "--labels", type=Path, help="Return only benchmark counts against frozen pairs"
    )
    args = parser.parse_args()
    pins = read(args.pins)
    require(set(pins) == set(project_ids(args.site)), "Site mismatch")
    labels = read(args.labels) if args.labels else None
    consumers = scan(args.site, pins, args.wheels)["calls"]
    out = {}
    for key, pin in pins.items():
        report = read(args.site / key / "report.json")
        path = args.wheels / pin["filename"]
        artifact = wheel(path, pin["sha256"], pin["name"], pin["version"])
        rows = classify(report, artifact, reconcile(report, path, pin), consumers[key])
        out[key] = measure(report, rows, labels[key]) if labels is not None else rows
    print(json.dumps(out, indent=1))
