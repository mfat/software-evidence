"""Intraprocedural control regions and bounded argument slices. No literal values."""

import ast

EXTRA = {
    'environment': {'os.getenv', 'os.environ.get', 'os.putenv', 'os.unsetenv'},
    'native': {
        'ctypes.CDLL',
        'ctypes.PyDLL',
        'ctypes.WinDLL',
        'ctypes.cdll.LoadLibrary',
    },
    'database': {'sqlite3.connect', 'psycopg.connect', 'sqlalchemy.create_engine'},
    'dynamic': {'exec', 'eval', 'compile', '__import__'},
    'privilege': {'os.setuid', 'os.setgid', 'os.seteuid', 'os.setegid', 'os.setgroups'},
    'background': {
        'threading.Thread',
        'asyncio.create_task',
        'GLib.timeout_add',
        'GLib.idle_add',
    },
    'delete': {'os.remove', 'os.unlink', 'shutil.rmtree', 'os.rmdir'},
}
C_RULES = {
    'getenv': 'environment',
    'setenv': 'environment',
    'dlopen': 'native',
    'sqlite3_open': 'database',
    'setuid': 'privilege',
    'setgid': 'privilege',
    'pthread_create': 'background',
    'unlink': 'delete',
    'remove': 'delete',
}
RULES = {symbol: key for key, names in EXTRA.items() for symbol in names}
USES = {
    'open',
    'io.open',
    'os.open',
    'os.replace',
    'os.remove',
    'os.unlink',
    'subprocess.run',
    'subprocess.Popen',
    'subprocess.call',
    'subprocess.check_call',
    'subprocess.check_output',
    'os.system',
}


def dotted(expr):
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        base = dotted(expr.value)
        return base + '.' + expr.attr if base else ''
    return ''


def origin(expr, env):
    if expr is None:
        return 'unresolved', []
    if isinstance(expr, ast.Name):
        return env.get(expr.id, ('unresolved', []))
    if isinstance(expr, ast.Constant):
        return 'constant', [expr.lineno]
    return 'unresolved', [expr.lineno]


def analyze(tree):
    values, regions, extra = [], [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = dotted(node.func)
            if name in RULES:
                extra.append([node.lineno, node.col_offset, name, RULES[name]])

    def block(body, env, parent):
        for stmt in body:
            line = stmt.lineno
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                args = getattr(stmt, 'args', None)
                fresh = (
                    {
                        arg.arg: ('parameter', [arg.lineno])
                        for arg in args.args + args.posonlyargs + args.kwonlyargs
                    }
                    if args
                    else {}
                )
                block(stmt.body, fresh, None)
                env.pop(stmt.name, None)
                continue
            if isinstance(
                stmt,
                (
                    ast.If,
                    ast.For,
                    ast.While,
                    ast.AsyncFor,
                    ast.Try,
                    ast.TryStar,
                    ast.With,
                    ast.AsyncWith,
                    ast.Match,
                ),
            ):
                if isinstance(stmt, ast.If) and any(
                    isinstance(n, ast.NamedExpr) for n in ast.walk(stmt.test)
                ):
                    env.clear()
                kind = type(stmt).__name__
                branches = [
                    ('body', getattr(stmt, 'body', [])),
                    ('else', getattr(stmt, 'orelse', [])),
                    ('finally', getattr(stmt, 'finalbody', [])),
                ]
                branches.extend(('except', h.body) for h in getattr(stmt, 'handlers', []))
                branches.extend(('case', c.body) for c in getattr(stmt, 'cases', []))
                for label, branch in branches:
                    if branch:
                        regions.append(
                            [
                                line,
                                kind,
                                label,
                                branch[0].lineno,
                                branch[-1].end_lineno,
                                parent,
                            ]
                        )
                        block(branch, env.copy() if isinstance(stmt, ast.If) else {}, line)
                env.clear()
                continue
            if any(
                isinstance(n, (ast.NamedExpr, ast.Lambda, ast.comprehension)) for n in ast.walk(stmt)
            ):
                env.clear()
            for call in ast.walk(stmt):
                if not isinstance(call, ast.Call):
                    continue
                symbol = dotted(call.func)
                if symbol not in USES:
                    continue
                arg = (
                    call.args[0]
                    if call.args
                    else next(
                        (
                            kw.value
                            for kw in call.keywords
                            if kw.arg in ('file', 'path', 'args', 'src', 'command')
                        ),
                        None,
                    )
                )
                kind, path = origin(arg, env)
                values.append([call.lineno, call.col_offset, symbol, kind, path, parent])
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
            ):
                kind, path = origin(stmt.value, env)
                env[stmt.targets[0].id] = (
                    (kind, path + [line]) if len(path) < 32 else ('unresolved', [])
                )
            elif isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                regions.append([line, type(stmt).__name__, 'exit', line, stmt.end_lineno, parent])
                break
            elif not isinstance(stmt, ast.Expr) or any(
                isinstance(n, ast.NamedExpr) for n in ast.walk(stmt)
            ):
                env.clear()

    block(tree.body, {}, None)
    return values, regions, extra


def control_edges(tree):
    """Branch-level CFG. Targets are statement locations, not executed-line claims."""
    edges = []

    def point(stmt):
        return [stmt.lineno, stmt.col_offset] if stmt else None

    def sequence(body, following=None, loop=None):
        target = following
        for stmt in reversed(body):
            here = point(stmt)

            def edge(label, dest, here=here):
                edges.append([here, label, dest])

            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                sequence(stmt.body)
            elif isinstance(stmt, ast.If):
                edge('true', sequence(stmt.body, target, loop))
                edge('false', sequence(stmt.orelse, target, loop))
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                edge('iterate', sequence(stmt.body, here, (here, target)))
                edge('exhausted', sequence(stmt.orelse, target, loop))
            elif isinstance(stmt, (ast.Try, ast.TryStar)):
                end = sequence(stmt.finalbody, target, loop)
                edge('try', sequence(stmt.body, sequence(stmt.orelse, end, loop), loop))
                for handler in stmt.handlers:
                    edge('possible handler', sequence(handler.body, end, loop))
                edge('exception propagation unresolved', None)
            elif isinstance(stmt, (ast.Return, ast.Raise)):
                edge(type(stmt).__name__, None)
            elif isinstance(stmt, (ast.Continue, ast.Break)):
                edge(
                    type(stmt).__name__,
                    loop[int(isinstance(stmt, ast.Break))] if loop else None,
                )
            elif isinstance(stmt, (ast.With, ast.AsyncWith, ast.Match)):
                edge('unsupported region', None)
            elif target is None or target[0] <= stmt.lineno:
                edge('end or loop', target)
            target = here
        return target

    sequence(tree.body)
    return edges
