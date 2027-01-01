"""Rebuild private survey packs or replay the locked, source-free trial inputs."""

import argparse
import json
from pathlib import Path

from portal import core
from portal import qa_dual as dual
from portal import qa_protocol as protocol
from portal.qa_inventory import digest

DATA = Path(__file__).resolve().parents[1] / "data/qa/blind"


def control(a):
    variants = [
        dict(a, polarity="no" if a["polarity"] == "yes" else "yes"),
        dict(a),
        dict(a, condition="different case: " + a["condition"]),
        dict(a, subject="other: " + a["subject"]),
    ]
    return [dual.relation(a, b) == "contradiction" for b in variants]


def load_inputs(pack, name, role, folder):
    rows = json.loads((folder / f"{name}.json").read_text())
    draft = {
        "binding": pack["binding"],
        "role": role,
        "reader": role,
        "units": rows["units"],
    }
    seal = dual.find(pack, draft)
    return [
        draft,
        {
            "seal": digest(seal),
            "claims": rows["claims"],
            "unresolved": rows.get("unresolved", {}),
        },
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True)
    for pin in (DATA / "pins.txt").read_text().splitlines():
        repo, sha = pin.split()
        name = repo.split("/")[1]
        pack = dual.prepare(
            protocol.request(repo, None, sha, True), args.root / name, ["index.js"]
        )
        result = pack
        if args.replay:
            inputs = [
                load_inputs(pack, name, role, args.replay / role) for role in dual.ROLES
            ]
            result = dual.compare(pack, inputs)
            result["controls"] = (
                control(inputs[0][1]["claims"][0]) if inputs[0][1]["claims"] else []
            )
        (args.out / f"{name}.json").write_bytes(core.encode(result))


if __name__ == "__main__":
    main()
