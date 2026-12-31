"""Phase 17. Score file-local analyzers at fixed boundaries, without executing targets."""

import argparse
import ast
import json
import logging
import subprocess
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from portal.core import read, require
from tools.flow_benchmark import metrics
from tools.python_reference import SYMBOLS


def extract(source):
    import libcst as c
    from libcst import metadata as m

    wrapper = m.MetadataWrapper(c.parse_module(source))
    meta = wrapper.resolve_many(
        [m.PositionProvider, m.QualifiedNameProvider, m.ParentNodeProvider]
    )
    positions = meta[m.PositionProvider]
    parents = meta[m.ParentNodeProvider]
    names = meta[m.QualifiedNameProvider]

    def qualified(node):
        q = names[node]
        values = q() if callable(q) else q
        if len(values) == 1:
            return next(iter(values)).name
        return ""

    defs = {}
    for node in positions:
        if isinstance(node, c.FunctionDef):
            defs[qualified(node.name)] = positions[node.name].start.line
    sites = defaultdict(set)
    links = set()
    for node in positions:
        if not isinstance(node, c.Call):
            continue
        parent = parents[node]
        while parent in parents and not isinstance(
            parent, (c.FunctionDef, c.Lambda, c.ClassDef)
        ):
            parent = parents[parent]
        if not isinstance(parent, c.FunctionDef):
            continue
        owner = positions[parent.name].start.line
        symbol = qualified(node.func)
        symbol = symbol.removeprefix("builtins.")
        if symbol in SYMBOLS:
            sites[positions[node].start.line, symbol.split(".")[-1]].add(owner)
        if symbol and symbol in defs:
            links.add((owner, defs[symbol]))
    return dict(sites), links


def analyze(task):
    from code2flow.engine import map_it
    from pyan.analyzer import CallGraphVisitor

    logging.disable(logging.CRITICAL)
    root, commit, path = task
    source = subprocess.check_output(
        ["git", "cat-file", "blob", commit + ":" + path], cwd=root
    )
    errors = {}
    edges = {}
    sites = {}
    try:
        sites, edges["libcst"] = extract(source)
    except Exception as e:  # noqa: BLE001 - record third-party failures, retain denominator
        errors["libcst"] = type(e).__name__
    try:
        graph = CallGraphVisitor.from_sources([(source.decode("utf-8-sig"), "unit")])
        edges["pyan"] = {
            (a.ast_node.lineno, b.ast_node.lineno)
            for a, items in graph.uses_edges.items()
            for b in items
            if a.defined
            and b.defined
            and all(
                isinstance(n.ast_node, (ast.FunctionDef, ast.AsyncFunctionDef))
                for n in (a, b)
            )
        }
    except Exception as e:  # noqa: BLE001 - record third-party failures, retain denominator
        errors["pyan"] = type(e).__name__
    try:
        with tempfile.TemporaryDirectory() as folder:
            unit = Path(folder) / "unit.py"
            unit.write_bytes(source)
            _, _, calls = map_it([str(unit)], "py", True, [], [], [], [], False, None)
            edges["code2flow"] = {
                (e.node0.line_number, e.node1.line_number) for e in calls
            }
    except Exception as e:  # noqa: BLE001 - record third-party failures, retain denominator
        errors["code2flow"] = type(e).__name__
    return sites, edges, errors


def score(labels, baseline, review, files, additional=None):
    fn = review["functions"]
    g = review["graph"]
    entries = {
        (fn[i]["path"], fn[i]["line"], fn[i]["name"])
        for *_, i in g["entries"]
        if i is not None
    }
    definitions = Counter((f["path"], f["line"], f["name"]) for f in fn)
    prior_edges = defaultdict(set)
    prior_sites = defaultdict(set)
    for f in fn:
        for _, _, target in f["calls"]:
            if target is not None and fn[target]["path"] == f["path"]:
                prior_edges[f["path"]].add((f["line"], fn[target]["line"]))
    for _, path, line, api, _, owner, *_ in g["effects"]:
        if owner is not None:
            prior_sites[path, line, api.split(".")[-1]].add(fn[owner]["line"])
    rows = defaultdict(list)
    for pair, (actual, reason) in zip(
        labels["pairs"], baseline["results"], strict=True
    ):
        p, start, name, q, line, short, positive = pair
        known = (p, start, name) in entries and definitions[p, start, name] == 1
        sites, edges, _ = files[q]
        old = actual in ("TP", "FP")
        require(positive == (actual in ("TP", "FN")), "Label drift")
        rows["phase16"].append(old)
        rows["entry"].append(known)

        def reaches(owners, links, p=p, q=q, start=start):
            return bool(
                p == q
                and len(owners) == 1
                and any(x == start or (start, x) in links for x in owners)
            )

        rows["phase16_local"].append(
            reaches(prior_sites[q, line, short], prior_edges[q])
        )
        rows["sites_only"].append(
            old or (known and reaches(sites.get((line, short), set()), prior_edges[q]))
        )
        if additional is not None:
            edges["joern"] = additional.get(q, set())
        for tool in ("libcst", "pyan", "code2flow") + (
            ("joern",) if additional is not None else ()
        ):
            links = edges.get(tool, set())
            hit = reaches(sites.get((line, short), set()), links)
            rows[tool].append(hit)
            rows[tool + "_gated"].append(known and hit)
            rows[tool + "_union"].append(old or (known and hit))
            rows[tool + "_edges_only"].append(
                old or (known and reaches(prior_sites[q, line, short], links))
            )
        rows["combined"].append(
            old
            or any(
                rows[t + "_gated"][-1]
                for t in ("pyan", "libcst", "code2flow", "joern")
                if t + "_gated" in rows
            )
        )
    return dict(rows)


def summarize(pairs, hits, kinds):
    counts = Counter(
        ("T" if p[6] == hit else "F") + ("P" if hit else "N")
        for p, hit in zip(pairs, hits, strict=True)
    )
    return dict(
        metrics(counts),
        **{
            kind: sum(x for x, k in zip(hits, kinds, strict=True) if k == kind)
            for kind in ("direct", "indirect")
        },
    )


def main(args):
    folder = args.folder
    labels = read(folder / "labels.json")
    kinds = read(folder / "kinds.json")
    baseline = read(args.baseline)
    projects = {}
    extra = None
    if args.joern:
        extra = defaultdict(lambda: defaultdict(set))
        index = read(args.index)
        for raw in args.joern.read_text().splitlines():
            unit, a, b = raw.split("\t")
            if unit not in index:
                continue
            key, path = index[unit]
            if int(a) and int(b):
                extra[key][path].add((int(a), int(b)))
            else:
                extra[key][path]
        require(
            sum(map(len, extra.values())) == len(index), "Joern omitted input files"
        )

    allrows = defaultdict(list)
    pairs = []
    types = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for key, data in labels.items():
            repo = read(args.site / key / "report.json")
            require(
                repo["release"]["commit"] == baseline[key]["commit"] == data["commit"],
                "Wrong revision",
            )
            paths = sorted({path for p in data["pairs"] for path in (p[0], p[3])})
            if extra is not None:
                require(set(extra[key]) == set(paths), "Joern path mismatch")
            require(
                repo["generator"]["sha256"] == baseline[key]["generator"],
                "Wrong generator",
            )
            tasks = [(args.clones / key, data["commit"], path) for path in paths]
            files = dict(zip(paths, pool.map(analyze, tasks), strict=True))
            rows = score(
                data,
                baseline[key],
                repo["review"],
                files,
                extra[key] if extra is not None else None,
            )
            projects[key] = {
                "commit": data["commit"],
                "files": len(paths),
                "errors": {p: r[2] for p, r in files.items() if r[2]},
                "hits": {k: [i for i, b in enumerate(v) if b] for k, v in rows.items()},
            }
            for k, v in rows.items():
                allrows[k].extend(v)
            pairs.extend(data["pairs"])
            types.extend(kinds[key])
    print(
        json.dumps(
            {
                "summary": {k: summarize(pairs, v, types) for k, v in allrows.items()},
                "projects": projects,
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("site", type=Path)
    parser.add_argument("--folder", type=Path, default=Path("data/phase16"))
    parser.add_argument(
        "--baseline", type=Path, default=Path("evidence/phase16-python-hold.json")
    )
    parser.add_argument("--joern", type=Path)
    parser.add_argument("--index", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    main(parser.parse_args())
