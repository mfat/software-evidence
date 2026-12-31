"""Read pinned GtkBuilder XML only, without loading targets or custom widgets."""

import json
import subprocess
import sys
from collections import Counter
from xml.etree import ElementTree as ET


def inventory(root, revision):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    files = {}
    for path in (
        git("ls-tree", "-r", "--name-only", "-z", revision).decode().split("\0")
    ):
        if not path.endswith(".ui"):
            continue
        tree = ET.fromstring(git("cat-file", "blob", revision + ":" + path))
        if tree.tag != "interface":
            continue
        nodes = list(tree.iter("object"))
        files[path] = {
            "objects": len(nodes),
            "ids": sum(bool(x.get("id")) for x in nodes),
            "signals": len(list(tree.iter("signal"))),
            "classes": dict(sorted(Counter(n.get("class") for n in nodes).items())),
        }
    return {"commit": revision, "files": files}


if __name__ == "__main__":
    print(json.dumps(inventory(*sys.argv[1:]), indent=2))
