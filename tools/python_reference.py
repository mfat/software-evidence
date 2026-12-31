"""Generate blind Python lexical reference cases from pinned Git blobs.

No scanner imports. This is a source sampling instrument, not human ground truth.
"""

import argparse
import ast
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

APIS = {
    "os": "stat fstat access lstat unlink remove chmod rename replace mkdir makedirs rmdir listdir scandir walk open read write getcwd getenv putenv getpid chdir symlink link readlink system execv execve fork utime",
    "os.path": "exists isfile isdir getmtime getsize islink lexists",
    "os.environ": "get setdefault pop",
    "subprocess": "Popen run check_call check_output call",
    "shutil": "move copy copy2 copyfile copytree rmtree which make_archive unpack_archive",
    "tempfile": "TemporaryDirectory NamedTemporaryFile mkstemp mkdtemp gettempdir",
    "socket": "socket getaddrinfo gethostname gethostbyname create_connection",
    "importlib": "import_module",
    "io": "open",
    "glob": "glob iglob",
    "logging": "info warning error debug exception",
    "asyncio": "create_task start_server open_connection",
    "sqlite3": "connect",
    "urllib.request": "urlopen urlretrieve",
}
SYMBOLS = {mod + "." + s for mod, words in APIS.items() for s in words.split()} | {
    "open"
}
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
SKIP = {
    "test",
    "tests",
    "scripts",
    ".venv",
    "venv",
    "docs",
    "tools",
    "testing",
    "examples",
    "node_modules",
    "__pycache__",
    "fixtures",
    "_vendor",
    "vendor",
    "benchmarks",
    "third_party",
    "testdata",
}


def rank(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).digest()


def body_calls(fn):
    pending = list(fn.body)
    while pending:
        n = pending.pop()
        if isinstance(n, (*FUNCTION, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(n, ast.Call):
            yield n
        pending.extend(ast.iter_child_nodes(n))


def module_cases(path, tree):
    defs = defaultdict(list)
    aliases = defaultdict(list)
    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) and not getattr(
            stmt, "level", 0
        ):
            for a in stmt.names:
                key = a.asname or a.name.split(".")[0]
                aliases[key].append(
                    (stmt.module + "." + a.name)
                    if isinstance(stmt, ast.ImportFrom)
                    else a.name
                    if a.asname
                    else key
                )
        if isinstance(stmt, FUNCTION):
            defs[stmt.name].append(stmt)
        if isinstance(stmt, ast.ClassDef):
            for fn in stmt.body:
                if isinstance(fn, FUNCTION):
                    defs[stmt.name + "." + fn.name].append(fn)
    methods = {k: v[0] for k, v in defs.items() if len(v) == 1}
    sites = defaultdict(list)
    links = defaultdict(list)
    for name, fn in methods.items():
        local = {
            a.arg for a in (*fn.args.args, *fn.args.posonlyargs, *fn.args.kwonlyargs)
        }
        local.update(
            x.id
            for x in ast.walk(fn)
            if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)
        )
        for call in body_calls(fn):
            expr = call.func
            parts = []
            while isinstance(expr, ast.Attribute):
                parts.append(expr.attr)
                expr = expr.value
            if not isinstance(expr, ast.Name):
                continue
            root = expr.id
            if root == "self" and len(parts) == 1 and "." in name:
                callee = name.split(".")[0] + "." + parts[0]
                if callee in methods:
                    links[name].append((callee, call.lineno))
                continue
            if root in local:
                continue
            if not parts and root in methods:
                links[name].append((root, call.lineno))
                continue
            prefixes = aliases.get(root, ["open"] if root == "open" else [])
            if len(prefixes) != 1:
                continue
            api = ".".join([prefixes[0], *reversed(parts)])
            if api not in SYMBOLS or api.split(".")[-1] != (
                parts[0] if parts else root
            ):
                continue
            sites[name].append((call.lineno, api.split(".")[-1], api))
    for name, fn in methods.items():
        if any(s.startswith("_") for s in name.split(".")) or name.startswith("test_"):
            continue
        for dest, via in [(name, None), *links[name]]:
            if via and dest == name:
                continue
            for line, short, api in sites[dest]:
                yield [path, fn.lineno, name, path, line, short, True], api, via


def leaves(path, tree):
    for obj in [tree] + [
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and not n.name.startswith("_")
    ]:
        for fn in obj.body:
            if (
                not isinstance(fn, FUNCTION)
                or fn.name.startswith("_")
                or fn.decorator_list
            ):
                continue
            if (
                len(fn.body) > 2
                or not isinstance(fn.body[-1], ast.Return)
                or any(body_calls(fn))
            ):
                continue
            if isinstance(fn.body[-1].value, (ast.Name, ast.Constant, ast.Attribute)):
                yield [
                    path,
                    fn.lineno,
                    ("" if obj == tree else obj.name + ".") + fn.name,
                ]


def inventory(root, commit, controls):
    files = subprocess.check_output(
        ["git", "ls-tree", "-r", "-z", commit], cwd=root
    ).split(b"\0")
    cases = {}
    for file in files:
        if not file.startswith(b"100") or not file.endswith(b".py"):
            continue
        meta, raw = file.split(b"\t", 1)
        path = raw.decode()
        if SKIP.intersection(path.split("/")[:-1]) or Path(path).name.startswith(
            "test_"
        ):
            continue
        source = subprocess.check_output(
            ["git", "cat-file", "blob", meta.split()[2]], cwd=root
        )
        try:
            tree = ast.parse(source)
        except (ValueError, SyntaxError, RecursionError):
            continue
        controls.extend(leaves(path, tree))
        counts = Counter(
            (n.lineno, n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id)
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))
        )
        for pair, api, via in module_cases(path, tree):
            if counts[pair[4], pair[5]] != 1:
                continue
            cases.setdefault(tuple(pair), (api, via))
    return sorted(cases.items(), key=lambda x: (x[1][1] is None, rank(x[0])))


def select(groups, limit):
    # Round-robin guarantees small repositories are represented before filling shortages.
    out = {k: [] for k in groups}
    for i in range(max(map(len, groups.values()))):
        for k in groups:
            if len(groups[k]) > i:
                out[k].append(groups[k][i])
                limit -= 1
                if not limit:
                    return out
    raise ValueError("Insufficient eligible cases")


def main(registry, clones, count):
    pins = {p.stem: json.loads(p.read_bytes()) for p in sorted(registry.glob("*.json"))}
    controls = defaultdict(list)
    groups = {
        k: inventory(clones / k, p["commit"], controls[k]) for k, p in pins.items()
    }
    chosen = select(groups, count)
    labels = {}
    for k, items in chosen.items():
        positives = [list(row) for row, _ in items]
        if not positives:
            raise ValueError("Empty project " + k)
        # No explicit call in each control body. Implicit effects are outside the task.
        negatives = []
        for start, row in zip(sorted(controls[k], key=rank)[:5], (positives * 5)):
            negatives.append(start + row[3:6] + [False])
        labels[k] = {
            "commit": pins[k]["commit"],
            "pairs": positives + negatives,
            "evidence": [list(e) for _, e in items],
        }
    print(json.dumps(labels, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    parser.add_argument("clones", type=Path)
    parser.add_argument("--count", type=int, default=500)
    args = parser.parse_args()
    main(args.registry, args.clones, args.count)
