"""Static packaging evidence. Never resolve a distribution from sys.path or load a target."""

import ast
import configparser
import re
import tomllib
from collections import defaultdict
from importlib.metadata import EntryPoint
from pathlib import PurePosixPath

INFERRED = {"typed API candidate", "documented API candidate"}
KINDS = {"console_scripts": "scripts", "gui_scripts": "gui-scripts"}
TOKEN = re.compile(r"[\w.-]{1,120}")


def declaration(group, name, value):
    if not all(isinstance(s, str) and TOKEN.fullmatch(s) for s in (group, name)):
        return
    if not isinstance(value, str) or len(value) > 512:
        return
    try:
        ep = EntryPoint(name=name, value=value.strip(), group=group)
        mod, attr = ep.module, ep.attr
    except (ValueError, AttributeError, AssertionError):
        # A value that is not MODULE:ATTR. Python 3.13 reports it with an assertion, earlier versions differently.
        return
    if not attr or not all(n.isidentifier() for n in (mod + "." + attr).split(".")):
        return
    return group, name, mod, attr


def literal_setup(text):
    tree = ast.parse(text)
    names = set()
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.module in ("setuptools", "distutils.core")
            and not stmt.level
        ):
            names.update(a.asname or a.name for a in stmt.names if a.name == "setup")
        if isinstance(stmt, ast.Import):
            names.update(
                (a.asname or a.name) + ".setup"
                for a in stmt.names
                if a.name == "setuptools"
            )
    shadowed = {
        n.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))
    }
    shadowed.update(
        n.name
        for n in tree.body
        if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
    )
    names = {name for name in names if name.partition(".")[0] not in shadowed}
    calls = [
        s.value
        for s in tree.body
        if isinstance(s, ast.Expr)
        and isinstance(s.value, ast.Call)
        and ast.unparse(s.value.func) in names
    ]
    if len(calls) != 1:
        return {}
    result = {}
    for kw in calls[0].keywords:
        if kw.arg in ("entry_points", "py_modules"):
            try:
                result[kw.arg] = ast.literal_eval(kw.value)
            except (TypeError, ValueError):
                continue
    return result


def declarations(path, raw):
    """Return sanitized declarations and configured single-file module names."""
    entries = set()
    modules = set()

    def add(group, name, target):
        entry = declaration(group, name, target)
        if entry:
            entries.add(entry)

    def lines(group, values):
        if isinstance(values, str):
            values = values.splitlines()
        if isinstance(values, (list, tuple)):
            for row in values:
                if isinstance(row, str) and "=" in row:
                    name, target = row.split("=", 1)
                    add(group, name.strip(), target)

    def single(values):
        if isinstance(values, (list, tuple)):
            modules.update(v for v in values if isinstance(v, str) and v.isidentifier())

    try:
        text = raw.decode("utf-8-sig")
        if path.endswith("pyproject.toml"):
            table = tomllib.loads(text)
            project = table.get("project", {})
            tool = table.get("tool", {})
            single(tool.get("setuptools", {}).get("py-modules"))
            for group, key in KINDS.items():
                for name, target in project.get(key, {}).items():
                    add(group, name, target)
            for group, items in project.get("entry-points", {}).items():
                for name, target in items.items():
                    add(group, name, target)
            for name, target in tool.get("poetry", {}).get("scripts", {}).items():
                add("console_scripts", name, target)
        elif path.endswith("setup.cfg"):
            cfg = configparser.ConfigParser(interpolation=None)
            cfg.optionxform = str
            cfg.read_string(text)
            single(re.split(r"[,\s]+", cfg.get("options", "py_modules", fallback="")))
            for group, values in (
                cfg["options.entry_points"].items()
                if cfg.has_section("options.entry_points")
                else ()
            ):
                lines(group, values)
        elif path.endswith("setup.py"):
            options = literal_setup(text)
            single(options.get("py_modules"))
            for group, items in options.get("entry_points", {}).items():
                lines(group, items)
    except (
        AttributeError,
        ValueError,
        TypeError,
        SyntaxError,
        RecursionError,
        configparser.Error,
    ):
        return set(), set()
    return entries, modules


def annotate(functions, facts, selected, manifests, exports):
    """Keep candidate roots separate from declared commands and package layout hints."""
    by_root = defaultdict(set)
    singles = set()
    for path, raw in manifests:
        prefix = path.rpartition("/")[0]
        if prefix:
            prefix += "/"
        entries, modules = declarations(path, raw)
        for group, name, mod, attr in entries:
            by_root[prefix, group, name].add((path, mod, attr))
        singles.update(
            prefix + base + n + ".py" for n in modules for base in ("", "src/")
        )
    index = defaultdict(list)
    for i, f in enumerate(functions):
        if f["path"].endswith(".py"):
            index[f["path"], f["name"]].append(i)
    declared = []
    for (prefix, group, name), items in sorted(by_root.items()):
        targets = set()
        path, mod, attr = min(items)
        if len({(m, a) for _, m, a in items}) == 1:
            stem = mod.replace(".", "/")
            files = {
                prefix + b + stem + suffix
                for b in ("", "src/")
                for suffix in (".py", "/__init__.py")
            } & selected
            if len(files) == 1:
                file = next(iter(files))
                if "." not in attr:
                    dest = exports.get((file, attr))
                    if dest is not None:
                        targets.add(dest)
                elif (
                    attr.count(".") == 1
                    and sum(
                        p == file and name == attr.partition(".")[0]
                        for p, name, _, _ in facts["classes"]
                    )
                    == 1
                ):
                    targets.update(index[file, attr])
        target = next(iter(targets)) if len(targets) == 1 else None
        facts["entries"].append(
            [KINDS.get(group, "entry-points"), path, 1, name, target]
        )
        declared.append(
            [path, group, name, target, mod if target is not None else None]
        )
    inferred = {}
    explicit = {
        e[-1]
        for e in facts["entries"]
        if e[0]
        in (
            "public API",
            "declared public API",
            "scripts",
            "gui-scripts",
            "entry-points",
        )
    }
    for kind, _, _, _, i in facts["entries"]:
        if kind not in INFERRED or i is None:
            continue
        file = functions[i]["path"]
        parent = PurePosixPath(file).parent
        supported = file in singles
        if parent != PurePosixPath(".") and parent.name != "src":
            supported = True
            for d in (parent, *parent.parents):
                if not d.parts or d.name == "src":
                    break
                if str(d / "__init__.py") not in selected:
                    supported = False
                    break
        inferred[str(i)] = (
            "explicit" if i in explicit else "layout" if supported else "unconfirmed"
        )
    facts["semantic"]["python_access"] = {
        "inferred": inferred,
        "registrations": declared,
    }
