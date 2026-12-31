"""Evaluate source guesses against frozen wheel labels. Keep publication separate from execution."""

import argparse
import json
from collections import Counter
from pathlib import Path

from portal.core import read, require
from portal.review_access import INFERRED, KINDS
from tools.benchmark import project_ids
from tools.flow_benchmark import metrics, score
from tools.python_wheel import assess, wheel
from tools.python_wheel_reference import records, summary


def routes(report):
    review = report["review"]
    for kind, _, _, name, i in review["graph"]["entries"]:
        if kind in ("scripts", "gui-scripts", "entry-points") and i is not None:
            f = review["functions"][i]
            module = (
                f["path"]
                .removeprefix("src/")
                .removesuffix(".py")
                .removesuffix("/__init__")
                .replace("/", ".")
            )
            yield kind, name, module, f["name"]


def route_scores(report, truth):
    found = set(routes(report))
    return {
        "TP": len(found & truth),
        "FP": len(found - truth),
        "FN": len(truth - found),
    }


def project(before, after, oracle, artifact, labels):
    require(
        before["project"] == after["project"]
        and before["release"]["commit"]
        == after["release"]["commit"]
        == labels["commit"],
        "Pin mismatch",
    )
    result = assess(after, artifact)
    review = after["review"]
    graph = review["graph"]
    evidence = review["facts"]["semantic"]["python_access"]
    require(not oracle["skipped"], "Incomplete definition reference")
    require(
        set(artifact[1]) == set(map(tuple, oracle["routes"])),
        "Metadata parser disagreement",
    )
    truth = {
        (KINDS.get(group, "entry-points"), name, module, attr)
        for group, name, module, attr in oracle["routes"]
    }
    result["baseline_routes"] = route_scores(before, truth)
    result["source_routes"] = route_scores(after, truth)
    result["missed_routes"] = sorted(truth - set(routes(after)))
    result["extra_routes"] = sorted(set(routes(after)) - truth)
    decisions = {k: Counter() for k in ("accept_all", "layout", "exact", "explicit")}
    groups = Counter()
    misses = []
    for key, level in evidence["inferred"].items():
        f = review["functions"][int(key)]
        path = f["path"]
        positive = any(
            f["name"] in oracle["symbols"].get(p, ())
            for p in {path, path.removeprefix("src/")}
        )
        groups[level] += 1
        exact = result["inferred"][key] == "identical"
        if not positive or not exact or level == "unconfirmed":
            misses.append([int(key), level, positive])
        for name, hit in [
            ("accept_all", True),
            ("layout", level != "unconfirmed"),
            ("exact", exact),
            ("explicit", level == "explicit"),
        ]:
            decisions[name][
                ("T" if positive == hit else "F") + ("P" if hit else "N")
            ] += 1
    result.update(
        candidates={k: metrics(v) for k, v in decisions.items()},
        levels=dict(sorted(groups.items())),
        exceptions=misses,
    )
    # Remove only unsupported inference witnesses. Other types of roots are unchanged.
    eligible = {
        j
        for j, (kind, _, _, _, i) in enumerate(graph["entries"])
        if kind not in INFERRED or result["inferred"].get(str(i)) == "identical"
    }
    reduced = {k: v for k, v in graph.items() if k != "scope"}
    reduced["reverse"] = [
        [j for j in refs if j in eligible] for refs in graph["reverse"]
    ]
    result["filtered_paths"] = score(
        dict(after, review=dict(review, graph=reduced)), labels
    )["metrics"]
    result["filtered_first"] = len(
        {
            i
            for j, i in graph["scope"]["first"]
            if j in eligible and graph["effects"][i][1].endswith(".py")
        }
    )
    return result


def pooled(rows):
    def total(records):
        counts = Counter()
        for row in records:
            counts.update(
                {k: v for k, v in row.items() if k in ("TP", "FP", "TN", "FN")}
            )
        return metrics(counts)

    result = {
        k: total(r[k] for r in rows.values())
        for k in ("baseline_routes", "source_routes", "filtered_paths")
    }
    for k in ("accept_all", "layout", "exact", "explicit"):
        result[k] = total(r["candidates"][k] for r in rows.values())
    for k in ("filtered_first", "after_inferred_filter", "only_registered"):
        result[k] = sum(r[k] for r in rows.values())
    return result


def run(folder, old, site, wheels):
    labels = read(folder / "labels.json")
    pins = read(folder / "wheels.json")
    frozen = read(folder / "distributions.json")
    require(
        set(project_ids(old, site)) == pins.keys() == labels.keys() == frozen.keys(),
        "Cohort mismatch",
    )
    rows = {}
    for key, oracle in records(pins, wheels):
        require(summary(oracle) == frozen[key], "Wheel reference mismatch")
        pin = pins[key]
        artifact = wheel(
            wheels / pin["filename"], pin["sha256"], pin["name"], pin["version"]
        )
        rows[key] = project(
            read(old / key / "report.json"),
            read(site / key / "report.json"),
            oracle,
            artifact,
            labels[key],
        )
    return {"pooled": pooled(rows), "projects": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("folder", "old", "site", "wheels"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.folder, args.old, args.site, args.wheels), indent=1))
