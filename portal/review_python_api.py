"""Conventional Python entry candidates, separate from explicit exports."""

import ast
from collections import Counter

from .review_scope import FIRST, classify

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def documented(path, tree, lookup, entries):
    # PEP 8 treats documented interfaces as public unless marked internal.
    # Require ordinary importable components and respect even dynamic __all__.
    parts = path[:-3].split("/")
    if classify(path) != FIRST or any(
        not part.isidentifier() or part.startswith("_") for part in parts
    ):
        return
    if any(isinstance(n, ast.Name) and n.id == "__all__" for n in ast.walk(tree)):
        return

    def bindings(body):
        counts = Counter()
        pending = list(body)
        while pending:
            node = pending.pop()
            if isinstance(node, (*FUNCTION, ast.ClassDef)):
                counts[node.name] += 1
            elif isinstance(node, ast.alias):
                counts[node.asname or node.name.split(".")[0]] += 1
            elif isinstance(node, ast.Name) and isinstance(
                node.ctx, (ast.Store, ast.Del)
            ):
                counts[node.id] += 1
            elif not isinstance(node, ast.Lambda):
                pending.extend(ast.iter_child_nodes(node))
        return counts

    def visible(node, counts):
        return (
            counts[node.name] == 1 and not node.name.startswith("_") and not counts["*"]
        )

    def add(node, key):
        doc = ast.get_docstring(node)
        if doc and doc.lstrip().casefold().startswith(("private", "internal")):
            return
        kind = "documented API candidate"
        if not doc:
            args = node.args
            params = [
                *args.posonlyargs,
                *args.args,
                *args.kwonlyargs,
                args.vararg,
                args.kwarg,
            ]
            if "." in key and params and params[0] and params[0].arg in ("self", "cls"):
                params = params[1:]
            if node.returns is None or any(a and not a.annotation for a in params):
                return
            kind = "typed API candidate"
        if any(
            isinstance(d, ast.Name) and d.id == "overload" for d in node.decorator_list
        ):
            return
        idx = lookup(path, key)
        if idx is not None:
            entries.append([kind, path, node.lineno, key, idx])

    names = bindings(tree.body)
    for node in tree.body:
        if (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Call)
            and isinstance(node.test.func, ast.Name)
            and node.test.func.id == "hasattr"
            and len(node.test.args) == 2
            and isinstance(node.test.args[1], ast.Constant)
            and isinstance(node.test.args[1].value, str)
        ):
            for child in node.body:
                if isinstance(child, FUNCTION) and visible(child, names):
                    add(child, child.name)
        if isinstance(node, FUNCTION) and visible(node, names):
            add(node, node.name)
        if isinstance(node, ast.ClassDef) and visible(node, names):
            methods = bindings(node.body)
            for fn in node.body:
                if isinstance(fn, FUNCTION) and visible(fn, methods):
                    add(fn, node.name + "." + fn.name)
