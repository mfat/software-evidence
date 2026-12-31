"""Bounded Jedi inference over a project-wide declaration projection.

Only synthesized identifiers, class hierarchies and simple factory expressions
reach Jedi. No import statements, target literals, decorators or search paths.
"""

import ast
import json
import subprocess
import sys
from pathlib import Path


def infer(lines, queries):
    import jedi
    import parso

    if (jedi.__version__, parso.__version__) != ("0.20.1", "0.8.7"):
        return "version mismatch", []
    jedi.settings.dynamic_params = False
    jedi.settings.dynamic_params_for_other_modules = False
    project = jedi.Project(
        ".", sys_path=[], smart_sys_path=False, load_unsafe_extensions=False
    )
    script = jedi.Script("\n".join(lines), project=project)
    results = []
    for line, col in queries:
        found = script.infer(line, col)
        results.append(
            found[0].line if len(found) == 1 and found[0].type == "function" else None
        )
    return "ready", results


if __name__ == "__main__":
    print(json.dumps(infer(*json.load(sys.stdin))))
    sys.exit()


def inspect(lines, queries):
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).resolve())],
            input=json.dumps([lines, queries]),
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
        return json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return "unavailable", []


def connect(models, scopes, functions, lookup, resolve, meta, dotted, imported, order):
    """Use Jedi only for an unresolved receiver with a unique source provider."""
    factories = {}
    classes = {}
    methods = {}
    for path, (_, _, blocked, bases, defs) in models.items():
        for cls in bases:
            if cls not in blocked:
                classes[path, cls] = "C" + str(len(classes))
        for name, fn in defs.items():
            if (
                "." in name
                or name in blocked
                or fn.decorator_list
                or not isinstance(fn, ast.FunctionDef)
            ):
                continue
            body = fn.body
            if len(body) > 1 and ast.get_docstring(fn) is not None:
                body = body[1:]
            if (
                len(body) == 2
                and isinstance(body[0], ast.Assign)
                and len(body[0].targets) == 1
                and isinstance(body[0].targets[0], ast.Name)
                and isinstance(body[1], ast.Return)
                and isinstance(body[1].value, ast.Name)
                and body[1].value.id == body[0].targets[0].id
            ):
                body = [ast.Return(value=body[0].value)]
            if (
                len(body) != 1
                or not isinstance(body[0], ast.Return)
                or not isinstance(body[0].value, ast.Call)
            ):
                continue
            target = dotted(body[0].value.func)
            if not target or target.split(".")[0] in {
                a.arg
                for a in (
                    *fn.args.args,
                    *fn.args.posonlyargs,
                    *fn.args.kwonlyargs,
                    fn.args.vararg,
                    fn.args.kwarg,
                )
                if a
            }:
                continue
            dest = resolve(path, target)
            if dest is None and target in bases:
                dest = (path, target)
            if dest and lookup(path, name) is not None:
                factories[path, name] = dest

    def provider(p, name):
        dest = resolve(p, name) or (p, name)
        if dest in factories and factories[dest] in classes:
            return dest

    queries = {}
    external = set(map(tuple, meta["external"]))
    for i, (_, local, writes, _, calls, args, declared) in scopes.items():
        f = functions[i]
        p = f["path"]
        node = models[p][4][f["name"]]
        defaults = {}
        for arg, value in list(
            zip(
                reversed(node.args.posonlyargs + node.args.args),
                reversed(node.args.defaults),
            )
        ) + list(zip(node.args.kwonlyargs, node.args.kw_defaults)):
            if (
                isinstance(value, ast.Call)
                and imported(models[p], dotted(value.func)) == "fastapi.Depends"
                and len(value.args) == 1
                and isinstance(value.args[0], ast.Name)
            ):
                defaults[arg.arg] = provider(p, value.args[0].id)
        for j, (line, _, target) in enumerate(f["calls"]):
            if target is not None or (i, j) in external:
                continue
            call = calls.get((line, *f["spans"][j]))
            if not call or not isinstance(call.func, ast.Attribute):
                continue
            recv = call.func.value
            source = None
            if isinstance(recv, ast.Name):
                if recv.id in local:
                    continue
                bindings = writes.get(recv.id, ())
                if len(bindings) == 1 and bindings[0][0] < line and recv.id not in args:
                    recv = bindings[0][1]
                elif not bindings and recv.id in defaults:
                    source = defaults[recv.id]
            if isinstance(recv, ast.Call):
                name = dotted(recv.func)
                if (
                    name
                    and name.split(".")[0]
                    not in args | writes.keys() | local.keys() | declared.keys()
                ):
                    source = provider(p, name)
            if source:
                queries.setdefault((source, call.func.attr), []).append((i, j))
    info = meta["jedi"] = {
        "status": "no queries",
        "queries": len(queries),
        "linked": 0,
        "omitted": 0,
    }
    if not queries:
        return
    lines = []
    targets = {}
    emitted = set()
    selected = []
    for source, attr in sorted(queries):
        cls = factories[source]
        hierarchy = order(cls)
        if (
            not hierarchy
            or any(c not in classes for c in hierarchy)
            or len(selected) >= 256
        ):
            info["omitted"] += 1
            continue
        selected.append((source, attr))
        for c in reversed(hierarchy):
            if c in emitted:
                continue
            emitted.add(c)
            p, k = c
            bases = [classes[resolve(p, b)] for b in models[p][3][k] if b != "object"]
            lines.append("class " + classes[c] + "(" + ",".join(bases) + "):")
            lines.append(" pass")
            for key, fn in models[p][4].items():
                if key.count(".") != 1 or not key.startswith(k + "."):
                    continue
                m = methods.setdefault(fn.name, "m" + str(len(methods)))
                lines.append(" def " + m + "(self): pass")
                if not fn.decorator_list:
                    targets[len(lines)] = lookup(p, key)
    positions = []
    for n, (source, attr) in enumerate(selected):
        lines.append(f"def f{n}(): return " + classes[factories[source]] + "()")
        lines.append(f"f{n}()." + methods.get(attr, "unknown"))
        positions.append((len(lines), len(lines[-1])))
    if not positions:
        info["status"] = "no supported hierarchy"
        return
    status, answers = inspect(lines, positions)
    info["status"] = status
    for key, answer in zip(selected, answers):
        dest = targets.get(answer)
        if dest is not None:
            for i, j in queries[key]:
                functions[i]["calls"][j][2] = dest
                meta["edges"].append([i, j, "Jedi factory"])
                info["linked"] += 1
