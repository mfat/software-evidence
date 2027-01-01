"""Replay the cross-model reverse reader against the blind trial's frozen facts. No inference is rerun."""

import argparse
from collections import Counter
from pathlib import Path

from portal import core
from portal import qa_dual as dual
from portal import qa_protocol as protocol
from portal.qa_inventory import digest

from .dual_trial import DATA

CROSS = DATA.parent / "cross"


def _inputs(pack, row, role, reader):
    draft = {"binding": pack["binding"], "role": role, "reader": reader, "units": row["units"]}
    return [draft, {"seal": digest(dual.find(pack, draft)), "claims": row["claims"],
                    "unresolved": row.get("unresolved", {})}]


RUNS = ("control", "guided")


def _restore(row, lines):
    """Stored counterexamples keep only their location. Refill the text from Git."""
    claims = []
    for c in row["claims"]:
        if c["counter"] is not None:
            ref = c["counter"]
            c = dict(c, counter=dict(ref, quote=dual.excerpt(lines, ref["path"], ref["start"], ref["end"])))
        claims.append(c)
    return dict(row, claims=claims)


def score(root, run):
    blind = {k: core.read(DATA / f"{k}.json") for k in ("forward", "audit", "reference")}
    cross = {k: core.read(CROSS / run / f"{k}.json") for k in ("reverse", "audit")}
    pins = (DATA / "pins.txt").read_text().splitlines()
    names = {line.split()[0].split("/")[1] for line in pins}
    core.require(all(set(t) == names for t in (*blind.values(), *cross.values())), "Cohort mismatch")
    totals, projects = Counter(), {}
    for line in pins:
        repo, sha = line.split()
        name = repo.split("/")[1]
        pack = dual.prepare(protocol.request(repo, None, sha, True), root / name, ["index.js"])
        inputs = [_inputs(pack, blind["forward"][name], "forward", "forward"),
                  _inputs(pack, _restore(cross["reverse"][name], dual.source(pack)), "reverse", "cross")]
        report = dual.compare(pack, inputs)
        reader = report["readers"][1]
        claims, refs = reader["reply"]["claims"], reader["seal"]["refs"]
        count = Counter(cross_claims=len(claims), cross_ranges=len(refs),
                        cross_counterexamples=sum(c["counter"] is not None for c in claims),
                        cross_denials=sum(c["polarity"] == "no" for c in claims),
                        contradiction_signals=sum(p["signal"] == "contradiction" for p in report["pairs"]))
        for c in claims:
            count["cross_confidence_" + c["confidence"]] += 1
        flagged = cross["audit"][name]["flagged_false"]
        core.require(all(type(i) is int and 0 <= i < len(claims) for i in flagged), "Invalid claim index")
        # A statement the scorer judged false counts as an overclaim unless the reader itself
        # attached the line that refutes it.
        count["cross_judged_false"] = len(flagged)
        count["cross_judged_false_with_own_counterexample"] = sum(claims[i]["counter"] is not None for i in flagged)
        count["cross_overclaims"] = sum(claims[i]["counter"] is None for i in flagged)
        marks = cross["audit"][name]["matches"]
        core.require(len(marks) == len(blind["reference"][name]) == 2, "Missing label")
        for (start, end, fact), old, idx in zip(blind["reference"][name], blind["audit"][name]["matches"],
                                                marks, strict=True):
            if idx is not None:
                core.require(type(idx) is int and 0 <= idx < len(claims), "Invalid claim index")
                core.require(any(refs[i]["start"] <= end and start <= refs[i]["end"] for i in claims[idx]["refs"]),
                             f"{name}: credited claim does not cite the fact's lines: {fact}")
            forward, same_family, other = old[0] is not None, old[1] is not None, idx is not None
            count["facts"] += 1
            count["forward"] += forward
            count["same_family_reverse"] += same_family
            count["cross_reverse"] += other
            count["pooled_same_family"] += forward or same_family
            count["pooled_cross"] += forward or other
            count["pooled_all_three"] += forward or same_family or other
            count["cross_only"] += other and not forward and not same_family
            count["missed_by_all"] += not (forward or same_family or other)
        projects[name] = dict(count)
        totals.update(count)
    return {"projects": projects, "totals": dict(totals)}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("clones", type=Path)
    args = p.parse_args()
    print(core.encode({run: score(args.clones, run) for run in RUNS}).decode(), end="")
