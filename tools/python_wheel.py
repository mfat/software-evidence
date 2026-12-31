"""Corroborate source-replay candidates with a local, pinned wheel. Never install or load it."""

import argparse
import hashlib
import io
import json
import re
import tempfile
import zipfile
from collections import Counter
from importlib.metadata import Distribution
from pathlib import Path

from portal.core import read, require
from portal.review_access import INFERRED, declaration


def normalized(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def wheel(path, digest, name, version):
    require(path.stat().st_size <= 128 * 1024**2, "Oversize distribution")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, "Wheel checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members = z.namelist()
        require(
            len(members) == len(set(members)) and len(members) < 50000,
            "Duplicate or excessive members",
        )
        require(
            sum(x.file_size for x in z.infolist()) <= 256 * 1024**2,
            "Oversize wheel contents",
        )
        info = [x for x in members if re.fullmatch(r"[^/]+\.dist-info/METADATA", x)]
        require(len(info) == 1, "Expected one distribution")
        prefix = info[0].removesuffix("METADATA")
        # Only fixed filenames enter the metadata reader. No archive extraction or path discovery.
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "source.dist-info"
            directory.mkdir()
            for filename in ("METADATA", "entry_points.txt"):
                if prefix + filename in members:
                    require(
                        z.getinfo(prefix + filename).file_size < 4194304,
                        "Oversize metadata",
                    )
                    (directory / filename).write_bytes(z.read(prefix + filename))
            dist = Distribution.at(directory)
            require(
                normalized(dist.name) == normalized(name) and dist.version == version,
                "Distribution identity mismatch",
            )
            routes = set()
            skipped = 0
            for entry in dist.entry_points:
                item = declaration(entry.group, entry.name, entry.value)
                if item:
                    routes.add(item)
                else:
                    skipped += 1
        modules = {}
        for filename in members:
            if not filename.endswith(".py"):
                continue
            key = re.sub(r"^[^/]+\.data/(purelib|platlib)/", "", filename)
            require(key not in modules, "Ambiguous module location")
            modules[key] = hashlib.sha256(z.read(filename)).hexdigest()
    return modules, routes, skipped


def assess(report, artifact):
    modules, routes, skipped = artifact
    files = {r["path"]: r["sha256"] for r in report["release"]["files"]}
    review = report["review"]
    functions = review["functions"]
    graph = review["graph"]
    access = review["facts"]["semantic"]["python_access"]
    outcomes = {}
    published = set()
    for key in access["inferred"]:
        i = int(key)
        path = functions[i]["path"]
        options = {path, path.removeprefix("src/")} & modules.keys()
        if len(options) != 1:
            status = "ambiguous" if options else "absent"
        elif modules[next(iter(options))] != files[path]:
            status = "different"
        else:
            status = "identical"
            published.add(i)
        outcomes[key] = status
    matched = set()
    registered = set()
    predictions = set()
    for path, group, name, index, module in access["registrations"]:
        if index is None:
            continue
        fn = functions[index]
        item = (group, name, module, fn["name"])
        predictions.add(item)
        if item not in routes:
            continue
        matched.add(item)
        stem = module.replace(".", "/")
        paths = {stem + ".py", stem + "/__init__.py"} & modules.keys()
        if len(paths) == 1 and modules[next(iter(paths))] == files[fn["path"]]:
            registered.add(index)
    retained = set()
    only_registered = set()
    for j, (kind, _, _, _, target) in enumerate(graph["entries"]):
        if kind in INFERRED and target not in published:
            continue
        retained.add(j)
        if kind in ("scripts", "gui-scripts", "entry-points") and target in registered:
            only_registered.add(j)

    def count(roots):
        return sum(
            bool(roots.intersection(ids))
            for effect, ids in zip(graph["effects"], graph["reverse"], strict=True)
            if effect[1].endswith(".py")
        )

    return {
        "commit": report["release"]["commit"],
        "generator": report["generator"]["sha256"],
        "inferred": outcomes,
        "counts": dict(sorted(Counter(outcomes.values()).items())),
        "entry_points": {
            "declared": len(routes),
            "unscored": skipped,
            "resolved_source": len(predictions),
            "agreement": len(matched),
            "identical_targets": sorted(registered),
        },
        "after_inferred_filter": count(retained),
        "only_registered": count(only_registered),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("wheel", type=Path)
    for name in ("sha256", "name", "version"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            assess(
                read(args.report),
                wheel(args.wheel, args.sha256, args.name, args.version),
            ),
            indent=2,
        )
    )
