"""Measure sensitivity to inferred public surfaces on verified Python inventories."""

import argparse
import json
from collections import Counter
from pathlib import Path

from portal.core import read
from tools.benchmark import project_ids
from tools.flow_benchmark import score


def project(report, labels):
    review = report["review"]
    graph = review["graph"]
    entries = graph["entries"]
    ids = [i for i, e in enumerate(graph["effects"]) if e[1].endswith(".py")]
    set_ids = set(ids)
    scopes = graph["scope"]
    result = {}
    for mode, kinds in (
        ("all", set()),
        ("without_typed", {"typed API candidate"}),
        ("without_documented", {"documented API candidate"}),
        ("without_both", {"typed API candidate", "documented API candidate"}),
    ):
        excluded = {j for j, e in enumerate(entries) if e[0] in kinds}
        hits = [[j for j in refs if j not in excluded] for refs in graph["reverse"]]
        reduced = {k: v for k, v in graph.items() if k != "scope"}
        reduced["reverse"] = hits
        result[mode] = {
            "covered": sum(bool(hits[i]) for i in ids),
            "first_party_covered": len(
                {k for j, k in scopes["first"] if j not in excluded and k in set_ids}
            ),
            "metrics": score(dict(report, review=dict(review, graph=reduced)), labels)[
                "metrics"
            ],
        }
    result["libcst"] = review["facts"]["semantic"].get("libcst", "absent")
    result["rules"] = dict(
        sorted(
            Counter(
                r["rule"]
                for r in report["release"]["calls"]
                if r["path"].endswith(".py")
            ).items()
        )
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("labels", type=Path)
    args = parser.parse_args()
    labels = read(args.labels)
    print(
        json.dumps(
            {
                key: project(read(args.site / key / "report.json"), labels[key])
                for key in project_ids(args.site)
            },
            indent=1,
        )
    )
