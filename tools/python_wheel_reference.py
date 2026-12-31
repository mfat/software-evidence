"""Wheel-only structural oracle. No portal imports, scanner predictions or metadata API."""

import argparse
import ast
import configparser
import hashlib
import json
import re
import zipfile
from pathlib import Path


def reference(file, digest):
    if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
        raise ValueError("Wheel drift")
    symbols = {}
    routes = []
    skipped = []
    unsupported = 0
    with zipfile.ZipFile(file) as z:
        if sum(v.file_size for v in z.infolist()) > 256 * 1024**2:
            raise ValueError("Oversize")
        for p in sorted(z.namelist()):
            if p.endswith(".dist-info/entry_points.txt"):
                parser = configparser.ConfigParser(interpolation=None)
                parser.optionxform = str
                parser.read_string(z.read(p).decode())
                for group in parser.sections():
                    for name, value in parser[group].items():
                        target = value.partition("[")[0].strip()
                        module, sep, attr = target.partition(":")
                        if (
                            sep
                            and all(
                                x.isidentifier()
                                for x in (module + "." + attr).split(".")
                            )
                            and re.fullmatch(r"[\w.-]{1,120}", name)
                        ):
                            routes.append([group, name, module, attr])
                        else:
                            unsupported += 1
            if not p.endswith(".py"):
                continue
            path = re.sub(r"^[^/]+\.data/(purelib|platlib)/", "", p)
            try:
                tree = ast.parse(z.read(p))
            except (SyntaxError, ValueError, RecursionError):
                skipped.append(path)
                continue
            names = set()
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    names.add(node.name)
                if isinstance(node, ast.ClassDef):
                    names.update(
                        node.name + "." + m.name
                        for m in node.body
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                    )
            symbols[path] = sorted(names)
    return {
        "symbols": symbols,
        "routes": sorted(routes),
        "skipped": skipped,
        "unsupported": unsupported,
    }


def records(pins, folder):
    for k, p in pins.items():
        data = reference(folder / p["filename"], p["sha256"])
        yield k, data


def summary(data):
    return {
        "definitions": sum(map(len, data["symbols"].values())),
        "files": len(data["symbols"]),
        "skipped": data["skipped"],
        "routes": data["routes"],
        "unsupported": data["unsupported"],
        "sha256": hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pins", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            {
                k: summary(r)
                for k, r in records(json.loads(args.pins.read_bytes()), args.folder)
            },
            indent=1,
        )
    )
