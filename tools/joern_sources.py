"""Write only pinned Python blobs under synthetic names for a file-local Joern run."""

import json
import subprocess
import sys
from pathlib import Path


def stage(labels, clones, dest):
    dest.mkdir()
    index = {}
    for project, record in labels.items():
        for path in sorted({p[j] for p in record["pairs"] for j in (0, 3)}):
            name = f"unit{len(index):04d}.py"
            (dest / name).write_bytes(
                subprocess.check_output(
                    ["git", "cat-file", "blob", record["commit"] + ":" + path],
                    cwd=clones / project,
                )
            )
            index[name] = [project, path]
    return index


if __name__ == "__main__":
    print(
        json.dumps(
            stage(
                json.loads(Path(sys.argv[1]).read_text()),
                Path(sys.argv[2]),
                Path(sys.argv[3]),
            ),
            indent=2,
        )
    )
