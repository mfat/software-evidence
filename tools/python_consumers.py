"""Find direct, qualified references to inferred functions from other pinned wheels."""

import argparse
import ast
import hashlib
import json
import zipfile
from collections import defaultdict
from pathlib import Path

from portal.core import read, require
from portal.review_cst import available, imported_calls
from tools.python_wheel import wheel


def project_symbols(report, files):
    review = report["review"]
    release = {f["path"]: f["sha256"] for f in report["release"]["files"]}
    for index in review["facts"]["semantic"]["python_access"]["inferred"]:
        fn = review["functions"][int(index)]
        path = fn["path"]
        options = {path, path.removeprefix("src/")} & files.keys()
        if len(options) != 1:
            continue
        p = next(iter(options))
        if files[p] != release[path]:
            continue
        yield (
            p[:-3].removesuffix("/__init__").replace("/", ".") + "." + fn["name"],
            int(index),
        )


def scan(site, pins, folder):
    require(available(), "Install the pinned LibCST version")
    targets = defaultdict(set)
    sources = {}
    hits = {k: [] for k in pins}
    omitted = []
    for key, pin in pins.items():
        path = folder / pin["filename"]
        files, _, _ = wheel(path, pin["sha256"], pin["name"], pin["version"])
        for name, i in project_symbols(read(site / key / "report.json"), files):
            targets[name].add((key, i))
        sources[key] = (path, files)
    for key, (path, files) in sources.items():
        imports = {
            symbol.partition(".")[0]
            for symbol, refs in targets.items()
            if len(refs) == 1 and next(iter(refs))[0] != key
        }
        with zipfile.ZipFile(path) as z:
            for file in sorted(files):
                if file not in z.namelist():
                    omitted.append([key, file])
                    continue
                raw = z.read(file)
                require(hashlib.sha256(raw).hexdigest() == files[file], "Wheel changed")
                try:
                    text = raw.decode("utf-8-sig")
                    if len(text) > 250000:
                        omitted.append([key, file])
                        continue
                    tree = ast.parse(text)
                except (ValueError, SyntaxError, RecursionError):
                    omitted.append([key, file])
                    continue
                if not any(
                    (
                        isinstance(n, ast.ImportFrom)
                        and not n.level
                        and n.module.partition(".")[0] in imports
                    )
                    or (
                        isinstance(n, ast.Import)
                        and any(a.name.partition(".")[0] in imports for a in n.names)
                    )
                    for n in ast.walk(tree)
                ):
                    continue
                for (line, col), symbol in imported_calls(text).items():
                    refs = targets.get(symbol, set())
                    if len(refs) == 1:
                        dest, index = next(iter(refs))
                        if dest != key:
                            hits[dest].append([index, key, file, line, col])
    return {"calls": {k: sorted(v) for k, v in hits.items()}, "omitted": omitted}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("site", "pins", "wheels"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    print(json.dumps(scan(args.site, read(args.pins), args.wheels), indent=1))
