"""Replay sealed reader data. Model verdicts are inputs and never regenerated here."""

import argparse
from collections import Counter
from pathlib import Path

from portal import core
from portal import qa_dual as dual
from portal import qa_protocol as protocol
from portal.qa_inventory import digest

from .dual_trial import DATA, control


def score(root):
    labels = {
        k: core.read(DATA / f"{k}.json")
        for k in (
            "forward",
            "reverse",
            "audit",
            "reference",
            "stress",
            "predictions",
            "key",
            "judgments",
        )
    }
    pins = (DATA / "pins.txt").read_text().splitlines()
    names = {line.split()[0].split("/")[1] for line in pins}
    core.require(
        len(names) == len(pins) == 20 and all(set(t) == names for t in labels.values()),
        "Cohort mismatch",
    )
    totals = Counter()
    projects = {}
    for line in pins:
        repo, sha = line.split()
        name = repo.split("/")[1]
        data = {k: t[name] for k, t in labels.items()}
        pack = dual.prepare(
            protocol.request(repo, None, sha, True), root / name, ["index.js"]
        )
        inputs = []
        for role in dual.ROLES:
            row = data[role]
            draft = {
                "binding": pack["binding"],
                "role": role,
                "reader": role,
                "units": row["units"],
            }
            inputs.append(
                [
                    draft,
                    {
                        "seal": digest(dual.find(pack, draft)),
                        "claims": row["claims"],
                        "unresolved": row.get("unresolved", {}),
                    },
                ]
            )
        report = dual.compare(pack, inputs, judgments=data["judgments"])
        a, b = report["readers"]
        count = Counter(
            units=len(pack["tasks"]),
            outside=len(pack["outside"]),
            skipped=len(pack["skipped"]),
            parse_failures=len(pack["failures"]),
            unparsed=sum(v != "parsed" for v in pack["parsing"].values()),
            unresolved=sum(len(r["reply"]["unresolved"]) for r in (a, b)),
            partial=sum(
                u["status"] == "partial"
                for r in (a, b)
                for u in r["seal"]["draft"]["units"]
            ),
            not_found=sum(
                u["status"] == "not_found"
                for r in (a, b)
                for u in r["seal"]["draft"]["units"]
            ),
        )
        for scope, total in pack["inventory"]["scopes"].items():
            count["full inventory " + scope] = total
        for role, r, bad in zip(
            dual.ROLES, (a, b), data["audit"]["overclaims"], strict=True
        ):
            count[role + "_claims"] = len(r["reply"]["claims"])
            count[role + "_ranges"] = len(r["seal"]["refs"])
            count[role + "_overclaims"] = len(bad)
        core.require(len(data["reference"]) == 2, "Missing label")
        for (start, end, fact), pair in zip(
            data["reference"], data["audit"]["matches"], strict=True
        ):
            dual.excerpt(dual.source(pack), "index.js", start, end)
            count["facts"] += 1
            for key in ("syntax", "hits"):
                count[key] += int(
                    any(
                        start <= row[0] <= end
                        for task in pack["tasks"]
                        for row in task[key]
                    )
                )
            for role, r, idx in zip(dual.ROLES, (a, b), pair, strict=True):
                count[role] += int(idx is not None)
                if idx is not None:
                    claims = r["reply"]["claims"]
                    core.require(
                        type(idx) is int and 0 <= idx < len(claims),
                        "Invalid reference index",
                    )
                    refs = [r["seal"]["refs"][i] for i in claims[idx]["refs"]]
                    core.require(
                        any(
                            ref["start"] <= end and start <= ref["end"] for ref in refs
                        ),
                        f"{name} {role}: {fact}",
                    )
            count["both"] += int(None not in pair)
            count["either"] += int(pair != [None, None])
        universe = {
            f"{i}/{j}"
            for i in range(count["forward_claims"])
            for j in range(count["reverse_claims"])
        }
        actual = set(data["audit"]["conflicts"])
        core.require(actual <= universe, "Unknown conflict")
        count["all_pairs"] = len(universe)
        count["paired"] = len(report["pairs"])
        count["queue_before_review"] = len(dual.compare(pack, inputs)["queue"])
        for key in ("signal", "decision"):
            predicted = {
                p["id"]
                for p in report["pairs"]
                if (p["signal"] if key == "signal" else p["decision"]["verdict"])
                == "contradiction"
            }
            count[key + "_tp"] = len(predicted & actual)
            count[key + "_fp"] = len(predicted - actual)
            count[key + "_fn"] = len(actual - predicted)
            count[key + "_tn"] = len(universe - actual - predicted)
        checks = control(a["reply"]["claims"][0])
        count["flip_tp"] = int(checks[0])
        count["flip_fp"] = sum(checks[1:])
        core.require(
            data["stress"][0] == data["reference"][0][2]
            and data["key"] in (0, 1)
            and data["predictions"] in (0, 1),
            "Bad stress test",
        )
        count["choice_correct"] = int(data["key"] == data["predictions"])
        projects[name] = dict(count)
        totals.update(count)
    return {"projects": projects, "totals": dict(totals)}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("clones", type=Path)
    args = p.parse_args()
    print(core.encode(score(args.clones)).decode(), end="")
