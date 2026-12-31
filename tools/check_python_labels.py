"""Cross-check labeled source coordinates with Parso, independently of scanner output."""

import argparse
import json
import subprocess
from functools import lru_cache
from pathlib import Path

from portal.core import read, require


def verify(root, label):
    import parso

    @lru_cache(maxsize=32)
    def names(path):
        source = subprocess.check_output(
            ["git", "cat-file", "blob", label["commit"] + ":" + path], cwd=root
        )
        tree = parso.parse(source)
        return tree.get_used_names()

    def function(leaf):
        node = leaf.parent
        parts = []
        start = None
        while node:
            if node.type in ("classdef", "funcdef"):
                parts.append(node.name.value)
                if start is None:
                    start = node.start_pos[0]
            node = node.parent
        return start, ".".join(reversed(parts))

    kinds = []
    for p, l, f, q, n, s, positive in label["pairs"]:
        starts = [
            x
            for x in names(p)[f.split(".")[-1]]
            if x.start_pos[0] == l
            and x.parent.type == "funcdef"
            and function(x) == (l, f)
        ]
        ends = [
            x
            for x in names(q)[s]
            if x.start_pos[0] == n and x.get_next_leaf().value == "("
        ]
        require(
            len(starts) == 1 and len(ends) == 1,
            f"Check coordinates {p}:{l} {f} -> {q}:{n} {s}",
        )
        same = p == q and function(ends[0]) == (l, f)
        if positive and "evidence" in label:
            api, via = label["evidence"][len(kinds)]
            require(
                api.split(".")[-1] == s and (via is None) == same,
                "Lexical ownership mismatch",
            )
            if via:
                helper = function(ends[0])[1].split(".")[-1]
                require(
                    any(
                        x.start_pos[0] == via
                        and function(x) == (l, f)
                        and x.get_next_leaf().value == "("
                        for x in names(p)[helper]
                    ),
                    f"No helper call at {p}:{via}",
                )
        require(positive or not same, "Negative control shares lexical body")
        kinds.append("direct" if same else "indirect" if positive else "negative")
    return kinds


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("labels", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            {k: verify(args.clones / k, v) for k, v in read(args.labels).items()},
            indent=2,
        )
    )
