"""Export a blind review queue or validate its completed decisions against source pins."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import quote

from portal.core import read, require


def queue(labels, registry):
    tasks = {}
    for project, data in labels.items():
        pin = read(registry / (project + ".json"))
        require(data["commit"] == pin["commit"], "Revision mismatch")
        base = f"https://github.com/{pin['repo']}/blob/{pin['commit']}/"
        for pair in data["pairs"]:
            key = hashlib.sha256(
                json.dumps([project, pin["commit"], *pair[:6]]).encode()
            ).hexdigest()
            require(key not in tasks, "Duplicate review target")
            tasks[key] = {
                "entry": base + quote(pair[0]) + "#L" + str(pair[1]),
                "callable": pair[2],
                "operation": base + quote(pair[3]) + "#L" + str(pair[4]),
                "method": pair[5],
                "decision": None,
                "reason": "",
                "reviewer": "",
            }
    return dict(sorted(tasks.items()))


def validate(tasks, results):
    require(tasks.keys() == results.keys(), "Missing or unknown reviews")
    for key, source in tasks.items():
        item = results[key]
        require(
            item.keys() == source.keys()
            and all(
                item[field] == source[field]
                for field in source
                if field not in ("decision", "reason", "reviewer")
            ),
            "Changed source",
        )
        require(
            item["decision"] in ("reachable", "unreachable", "uncertain")
            and all(
                isinstance(item[field], str) and item[field].strip()
                for field in ("reviewer", "reason")
            ),
            "Incomplete review",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    tasks = queue(read(args.folder / "labels.json"), args.folder / "projects")
    if args.check:
        validate(tasks, read(args.check))
        print(
            f"{len(tasks)} decisions supplied. Verify reviewer identity and independence separately."
        )
    else:
        print(json.dumps(tasks, indent=2))
