"""Python subset of the flow benchmark. Preserve original graph indices for audits."""

import argparse
import json
from collections import Counter
from pathlib import Path

from portal.core import read, require
from portal.review_scope import FIRST

from .benchmark import operations, project_ids
from .check_discovery import summary
from .flow_benchmark import aggregate, score


def evaluate(report, labels):
    require(
        all(p[0].endswith(".py") and p[3].endswith(".py") for p in labels["pairs"]),
        "Non-Python label",
    )
    graph = report["review"]["graph"]
    scope = graph["scope"]
    files = {f["path"] for f in report["release"]["files"] if f["path"].endswith(".py")}
    indices = {i for i, row in enumerate(graph["effects"]) if row[1] in files}
    counts = Counter(scope["files"][graph["effects"][i][1]] for i in indices)
    first = [(j, k) for j, k in scope["first"] if k in indices]
    # Restrict witness sampling before ranking. Do not renumber operations.
    subset = dict(graph, scope=dict(scope, first=first))
    row = score(dict(report, review=dict(report["review"], graph=subset)), labels)
    hits = graph["reverse"]
    documented = {
        j for j, e in enumerate(graph["entries"]) if e[0] == "documented API candidate"
    }
    sample = row["sample"][:1]
    for witness in sample:
        witness.append(graph["effects"][witness[3]][4])
    row.update(
        files=len(files),
        operations=len(indices),
        covered=sum(bool(hits[i]) for i in indices),
        first_party=counts[FIRST],
        first_party_covered=len({k for _, k in first}),
        scope=dict(sorted(counts.items())),
        sample=sample,
        only_documented=sum(
            bool(hits[i]) and set(hits[i]) <= documented for i in indices
        ),
        unsupported=sorted(
            files.intersection(report["review"]["facts"]["semantic"]["unsupported"])
        ),
        skipped=sum(
            f["path"] in files and f["skip"] is not None
            for f in report["release"]["files"]
        ),
    )
    return row


def changes(before, after):
    def sites(report):
        return {
            key: v for key, v in operations(report).items() if key[0].endswith(".py")
        }

    a, b = sites(before), sites(after)
    same = a.keys() & b.keys()
    return {
        "common": len(same),
        "gained": sum(b[k] and not a[k] for k in same),
        "lost": sum(a[k] and not b[k] for k in same),
        "added": len(b) - len(same),
        "removed": len(a) - len(same),
    }


def measure(site, labels, baseline=None, kinds=None):
    rows = {}
    require(set(project_ids(site)) == labels.keys(), "Registry mismatch")
    for key in sorted(labels):
        path = site / key / "report.json"
        info = summary(path)
        report = read(path)
        row = evaluate(report, labels[key])
        if kinds is not None:
            rows_by_kind = Counter()
            for kind, (decision, _), pair in zip(
                kinds[key], row["results"], labels[key]["pairs"], strict=True
            ):
                require(
                    kind in (("direct", "indirect") if pair[6] else ("negative",)),
                    "Invalid pair kind",
                )
                rows_by_kind[kind + "_" + decision] += 1
            row["breakdown"] = dict(sorted(rows_by_kind.items()))
        row.update(commit=info["commit"], generator=info["generator"])
        if baseline:
            before = read(baseline / key / "report.json")
            require(
                before["project"] == report["project"]
                and before["release"]["commit"] == info["commit"],
                "Pin mismatch",
            )
            row["change"] = changes(before, report)
        rows[key] = row
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--kinds", type=Path)
    options = parser.parse_args()
    rows = measure(
        options.site,
        read(options.labels),
        options.baseline,
        read(options.kinds) if options.kinds else None,
    )
    result = aggregate(rows, read(options.audit)) if options.audit else rows
    print(json.dumps(result, indent=2))
