"""Conservative source-only enrichment. No target imports, compilers or build hooks."""

import ast
import re
import symtable
import sys
from collections import defaultdict
from pathlib import PurePosixPath

from . import c_inventory, review_dispatch, review_public
from .core import require
from .review_bindings import module
from .review_values import dotted

LIFE = {
    'do_startup',
    'do_shutdown',
    'do_activate',
    'do_command_line',
    'do_open',
    'showEvent',
    'closeEvent',
    'hideEvent',
    'paintEvent',
    'keyPressEvent',
    'mousePressEvent',
    'resizeEvent',
    'dragEnterEvent',
    'dropEvent',
    'timerEvent',
    'focusInEvent',
    'changeEvent',
}
SCHEDULE = {
    'asyncio.create_task': 0,
    'asyncio.ensure_future': 0,
    'asyncio.run': 0,
    'GLib.idle_add': 0,
    'GLib.timeout_add_seconds': 1,
    'GLib.timeout_add': 1,
    'QTimer.singleShot': 1,
}
SLOTS = {
    'activate',
    'startup',
    'shutdown',
    'open',
    'command_line',
    'local_command_line',
    'dispose',
    'finalize',
    'handle_local_options',
    'snapshot',
    'constructed',
    'map',
    'unmap',
}


def unique(rows):
    vals = set(rows)
    return next(iter(vals)) if len(vals) == 1 else None


def local_nodes(fn):
    todo = list(reversed(fn.body))
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            todo.extend(reversed(list(ast.iter_child_nodes(n))))


def model(path, tree, table):
    aliases = defaultdict(set)
    external = set()
    blocked = set()
    classes = {}
    methods = {}

    def register(stmt):
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for a in stmt.names:
                key = a.asname or a.name.split('.')[0]
                base = (
                    module(path, stmt.module, stmt.level)
                    if isinstance(stmt, ast.ImportFrom)
                    else a.name.replace('.', '/')
                )
                member = a.name if isinstance(stmt, ast.ImportFrom) else ''
                aliases[key].add((base, member))
                if base.split('/')[0] in sys.stdlib_module_names | {'gi', 'PyQt6', 'PySide6'}:
                    external.add(key)

    for stmt in tree.body:
        register(stmt)
        if isinstance(stmt, ast.Try):
            for sub in stmt.body + [child for h in stmt.handlers for child in h.body]:
                register(sub)
        if isinstance(stmt, ast.ClassDef):
            classes[stmt.name] = [dotted(b) for b in stmt.bases]
            for f in stmt.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods[stmt.name + '.' + f.name] = f
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            methods[stmt.name] = stmt
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            blocked.update(
                n.id for n in ast.walk(stmt) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
            )

    def nested(name, node):
        for part in local_nodes(node):
            if isinstance(part, (ast.FunctionDef, ast.AsyncFunctionDef)):
                key = name + '.' + part.name
                methods[key] = part
                nested(key, part)

    for name, node in list(methods.items()):
        nested(name, node)
    for name in aliases:
        sym = table.lookup(name)
        if sym.is_assigned() or sym.is_namespace():
            blocked.add(name)
    return aliases, external, blocked, classes, methods


def enrich(units, functions, events, facts, roots, contracts):
    ids = defaultdict(list)
    for i, f in enumerate(functions):
        ids[f['path'], f['name']].append(i)

    def lookup(p, name):
        return unique(ids.get((p, name), ()))

    modules = defaultdict(set)
    models = {}
    direct_imports = {}
    sources = {}
    meta = {'edges': [], 'external': [], 'ipc': [], 'deferred': [], 'unsupported': []}
    facts['semantic'] = meta
    meta['typescript'] = [
        [u.path, u.compiler, getattr(u, 'repairs', []), getattr(u, 'signature_sites', [])]
        for u, _ in units
        if hasattr(u, 'compiler')
    ]
    for u, _ in units:
        p = u.path
        text = '\n'.join(u.lines)
        sources[p] = text
        if not p.endswith('.py'):
            continue
        for alias in {p, *(p[len(r) + 1 :] for r in (*roots, 'src') if p.startswith(r + '/'))}:
            modules[alias[:-3]].add(p)
            if alias.endswith('/__init__.py'):
                modules[alias.removesuffix('/__init__.py')].add(p)
        try:
            tree = ast.parse(text)
            models[p] = model(p, tree, symtable.symtable(text, p, 'exec'))
            direct_imports[p] = {
                alias.asname or alias.name for stmt in tree.body if isinstance(stmt, ast.ImportFrom)
                for alias in stmt.names
            }
        except (SyntaxError, ValueError, RecursionError, KeyError):
            meta['unsupported'].append(p)

    def resolve(p, name, local=None):
        if not name or p not in models:
            return
        aliases, _, blocked, classes, _ = models[p]
        base, _, member = name.partition('.')
        if base in blocked:
            return
        if name in classes and not local:
            return p, name
        matches = set()
        for mod, attr in (local or aliases).get(base, ()):
            if member and attr:
                mod += '/' + attr
            target = unique(modules.get(mod, ()))
            if not target:
                return
            matches.add((target, member or attr))
        dest = unique(matches)
        # Follow static, unique re-exports only. Never import the package.
        seen = set()
        while dest and dest[0] in models:
            path, key = dest
            imports, _, invalid, defined, functions_in_module = models[path]
            if key not in imports:
                break
            if (dest in seen or len(seen) >= 8 or key in invalid
                    or key not in direct_imports[path] or '*' in imports
                    or key in defined or key in functions_in_module):
                return
            seen.add(dest)
            link = unique(imports[key])
            if not link or not link[1]:
                return
            source = unique(modules.get(link[0], ()))
            if not source:
                return
            dest = source, link[1]
        return dest

    from . import review_constraints, review_transport, review_python_api

    order = review_public.linearizer(models, resolve)

    def method(cls, name):
        if not cls:
            return
        if (cls[0], cls[1] + '.' + name) in ids:
            return lookup(cls[0], cls[1] + '.' + name)
        for path, base in order(cls) or ():
            if (path, base + '.' + name) in ids:
                return lookup(path, base + '.' + name)

    for path, model_info in models.items():
        review_transport.collect(path, model_info, local_nodes, facts.setdefault('extra', []))
        tree = ast.parse(sources[path])
        review_public.public(path, tree, models, resolve, lookup, facts['entries'])
        review_python_api.documented(path, tree, lookup, facts['entries'])
        review_public.prefix_callbacks(path, model_info, local_nodes, lookup, facts['entries'])

    receivers = defaultdict(set)
    scopes = {}
    wrappers = defaultdict(set)
    for p, (_, _, _, classes, defs) in models.items():
        review_dispatch.dispatch_tables(p, defs, local_nodes, lookup, facts['entries'])
        for name, fn in defs.items():
            i = lookup(p, name)
            if i is None:
                continue
            args = [a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs]
            cls = name.partition('.')[0] if '.' in name else ''
            local = defaultdict(set)
            declared = {}
            writes = defaultdict(list)
            calls = {}
            positional = len(fn.args.posonlyargs) + len(fn.args.args)
            if cls not in classes or ('self' in args and name.count('.') > 1):
                cls = ''
            args.extend(a.arg for a in (fn.args.vararg, fn.args.kwarg) if a)
            for n in local_nodes(fn):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    declared[n.name] = float('inf')
                if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    declared[n.id] = float('inf')
                if isinstance(n, ast.ImportFrom):
                    for alias in n.names:
                        declared[alias.asname or alias.name] = n.lineno
                        local[alias.asname or alias.name].add(
                            (module(p, n.module, n.level), alias.name)
                        )
                if isinstance(n, (ast.Global, ast.Nonlocal)):
                    args.extend(n.names)
                if isinstance(n, ast.Import):
                    args.extend(a.asname or a.name.split('.')[0] for a in n.names)
                if isinstance(n, (ast.Assign, ast.AnnAssign)):
                    for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                        writes[dotted(t)].append((n.lineno, n.value))
                if isinstance(n, ast.Call):
                    calls[n.lineno, n.col_offset, n.end_lineno, n.end_col_offset] = n
                    if dotted(n.func).endswith('.connect'):
                        for a in n.args[:1] if len(n.args) == 1 else n.args[1:2]:
                            if isinstance(a, ast.Name) and a.id in args[:positional]:
                                wrappers[i].add(args.index(a.id) - (1 if cls else 0))
            if i in wrappers:
                wrappers[i] = {slot for slot in wrappers[i] if args[slot + bool(cls)] not in writes}
            types = {}
            annotated = {}
            for arg in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs:
                if arg.arg in writes or not arg.annotation:
                    continue
                dest = resolve(p, dotted(arg.annotation))
                if dest and dest[0] in models and dest[1] in models[dest[0]][3]:
                    annotated[arg.arg] = dest
                    types[arg.arg] = (fn.lineno - 1, dest)
            for key, rows in writes.items():
                for ln, value in rows:
                    dest = (
                        resolve(
                            p,
                            dotted(value.func),
                            local if dotted(value.func).split('.')[0] in local else None,
                        )
                        if isinstance(value, ast.Call)
                        else None
                    )
                    if (
                        isinstance(value, ast.Call)
                        and dotted(value.func).split('.')[0] in set(args) | writes.keys()
                    ):
                        dest = None
                    if isinstance(value, ast.Name) and value.id in annotated:
                        dest = annotated[value.id]
                    if key.startswith('self.') and cls:
                        receivers[p, cls, key].add(dest)
                    elif len(rows) == 1 and dest:
                        types[key] = (ln, dest)
            scopes[i] = (cls, local, writes, types, calls, set(args), declared)
            if cls and fn.name in LIFE:
                bases = classes.get(cls, [])
                if any(
                    b.startswith(('Gtk.', 'Adw.', 'Gio.'))
                    or re.fullmatch(r'(?:QtWidgets\.)?Q[A-Z]\w*', b)
                    for b in bases
                ):
                    facts['entries'].append(['framework override', p, fn.lineno, name, i])

    def callback(p, cls, arg, shadowed):
        if isinstance(arg, ast.Lambda):
            if not isinstance(arg.body, ast.Call):
                return
            arg = arg.body.func
        name = dotted(arg)
        if name.startswith('self.') and cls:
            return method((p, cls), name[5:])
        if name not in shadowed:
            return lookup(p, name)

    scheduled = {(e['path'], e['line'], e['target']) for e in events}
    for i, (cls, local, writes, types, calls, args, declared) in scopes.items():
        f = functions[i]
        p = f['path']
        for j, row in enumerate(f['calls']):
            line, name, target = row
            call = calls.get((line, *f['spans'][j]))
            if not call:
                continue
            base = name.partition('.')[0]
            owner, _, attr = name.rpartition('.')
            rule = None
            if target is None:
                if (
                    isinstance(call.func, ast.Attribute)
                    and isinstance(call.func.value, ast.Call)
                    and dotted(call.func.value.func) == 'super'
                    and not call.func.value.args
                    and 'super' not in args
                    and 'super' not in writes
                    and cls
                ):
                    bases = models[p][3].get(cls, [])
                    if len(bases) == 1:
                        target = method(resolve(p, bases[0]), call.func.attr)
                        rule = 'super'
                elif isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Call):
                    factory = dotted(call.func.value.func)
                    root = factory.partition('.')[0]
                    if root not in args | writes.keys() and declared.get(root, 0) < line:
                        target = method(
                            resolve(p, factory, local if root in local else None), call.func.attr
                        )
                        rule = 'constructed receiver'
                elif (
                    isinstance(call.func, ast.Call)
                    and dotted(call.func.func) == 'getattr'
                    and len(call.func.args) == 2
                    and not call.func.keywords
                    and 'getattr'
                    not in args
                    | writes.keys()
                    | models[p][2]
                    | models[p][0].keys()
                    | models[p][4].keys()
                ):
                    obj, key = call.func.args
                    receiver = dotted(obj)
                    if (
                        isinstance(key, ast.Constant)
                        and isinstance(key.value, str)
                        and key.value.isidentifier()
                    ):
                        if receiver == 'self' and cls and 'self' not in writes:
                            target = method((p, cls), key.value)
                        elif receiver in types and types[receiver][0] < line:
                            target = method(types[receiver][1], key.value)
                        rule = 'literal method'
                elif name == 'dynamic':
                    continue
                elif owner == 'self' and cls and 'self' not in writes:
                    target = method((p, cls), attr)
                    rule = 'inherited'
                elif owner.startswith('self.') and cls and 'self' not in writes:
                    target = method(unique(receivers.get((p, cls, owner), ())), attr)
                    rule = 'attribute'
                elif owner in types and types[owner][0] < line:
                    target = method(types[owner][1], attr)
                    rule = 'instance'
                elif base not in args and base not in writes and declared.get(base, 0) < line:
                    dest = resolve(p, name, local if base in local else None)
                    target = method(dest, '__init__')
                    rule = 'constructor'
                    if (
                        target is None
                        and dest
                        and dest[1]
                        and '.' not in dest[1]
                        and dest[0] in models
                        and dest[1] not in models[dest[0]][2]
                    ):
                        target = lookup(*dest)
                        rule = 'imported function'
                if target is not None:
                    row[2] = target
                    meta['edges'].append([i, j, rule])
                elif (
                    base in models[p][1]
                    and base not in local
                    and base not in args
                    and base not in writes
                    and base not in models[p][2]
                    and base not in modules
                    and len(models[p][0][base]) == 1
                    and not any(m in modules for m, _ in models[p][0][base])
                ):
                    meta['external'].append([i, j])
            if target in wrappers:
                for slot in sorted(wrappers[target]):
                    if 0 <= slot < len(call.args):
                        dest = callback(p, cls, call.args[slot], args | writes.keys())
                        if dest is not None:
                            facts['entries'].append(
                                ['forwarded callback', p, line, functions[dest]['name'], dest]
                            )
            slot = SCHEDULE.get(name)
            if slot is None and base not in local:
                slot = review_public.loop_slot(models[p], name, args, writes, line)
            if name.endswith(('.submit', '.call_soon', '.add_done_callback')):
                slot = 0
            if slot is not None and slot < len(call.args):
                arg = call.args[slot]
                if name.startswith('asyncio.') and isinstance(arg, ast.Call):
                    arg = arg.func
                dest = callback(p, cls, arg, args | writes.keys())
                if dest is not None and (p, line, dest) not in scheduled:
                    facts['entries'].append(
                        ['scheduled callback', p, line, functions[dest]['name'], dest]
                    )
    review_dispatch.helper_receivers(functions, events, models, scopes, method, meta, resolve)
    from . import review_jedi, review_cst
    meta["libcst"] = "1.10.0" if review_cst.available() else "unavailable"
    review_jedi.connect(models, scopes, functions, lookup, resolve, meta, dotted, review_public.imported, order)
    c_edges(sources, functions, facts, lookup)
    review_constraints.analyze(sources, functions, models, scopes, meta)
    for spec in contracts:
        ipc(spec, functions, sources, lookup, meta)


def c_edges(sources, functions, facts, lookup):
    """Require a direct quoted header, declaration and unique non-static definition."""
    meta = facts['semantic']
    exports = defaultdict(list)
    declarations = {}
    headers = {}
    includes = {}
    for path, text in sources.items():
        if not path.endswith(('.c', '.h')):
            continue
        tokens = list(c_inventory._tokens(text))
        words = [w for w, _ in tokens]
        if path.endswith('.h'):
            declarations[path] = set(review_public.prototypes(words))
            headers[path] = {
                w for j, w in enumerate(words[:-1]) if words[j + 1] == '(' and w.isidentifier()
            }
            continue
        review_public.c_callbacks(path, text, tokens, words, lookup, facts['entries'])
        review_dispatch.c_registrations(path, text, tokens, words, lookup, facts['entries'])
        includes[path] = {
            str(PurePosixPath(path).parent / h)
            for h in re.findall(r'(?m)^\s*#\s*include\s*"([\w./-]+)"', text)
        }
        for j, w in enumerate(words[:-3]):
            if w == '->' and words[j + 1] in SLOTS and words[j + 2] == '=':
                target = lookup(path, words[j + 3])
                if target is not None:
                    facts['entries'].append(
                        [
                            'C lifecycle assignment',
                            path,
                            text.count('\n', 0, tokens[j][1]) + 1,
                            words[j + 3],
                            target,
                        ]
                    )
            if (
                w in ('g_idle_add', 'g_timeout_add', 'g_thread_new', 'g_task_run_in_thread')
                and words[j + 1] == '('
            ):
                pos = j + 2 if w == 'g_idle_add' else j + 4
                if pos < len(words) and (pos == j + 2 or words[pos - 1] == ','):
                    target = lookup(path, words[pos])
                    if target is not None:
                        facts['entries'].append(
                            [
                                'C scheduled callback',
                                path,
                                text.count('\n', 0, tokens[j][1]) + 1,
                                words[pos],
                                target,
                            ]
                        )
    line_cache = {path: sources[path].splitlines() for path in includes}
    for i, f in enumerate(functions):
        path = f['path']
        if path not in includes:
            continue
        text = sources[path]
        lines = line_cache[path]
        prefix = '\n'.join(lines[max(0, f['line'] - 5) : f['line']])
        prefix = re.split(r'\b' + re.escape(f['name']) + r'\s*\(', prefix)[0]
        if not re.search(r'\bstatic\b', prefix.split('}')[-1].split(';')[-1]):
            exports[f['name']].append(i)
    by_header = defaultdict(list)
    for symbol, defs in exports.items():
        for idx in defs:
            for header in includes[functions[idx]['path']]:
                if symbol in declarations.get(header, ()):
                    by_header[header, symbol].append(idx)
    for i, f in enumerate(functions):
        p = f['path']
        if p not in includes:
            continue
        if {idx for h in includes[p] for idx in by_header.get((h, f['name']), ())} == {i}:
            facts['entries'].append(['C header API', p, f['line'], f['name'], i])
        for j, row in enumerate(f['calls']):
            _, symbol, target = row
            if target is not None:
                continue
            dst = unique(idx for h in includes[p] for idx in by_header.get((h, symbol), ()))
            if dst is None:
                dst = unique(exports.get(symbol, ()))
            if dst is None:
                continue
            other = functions[dst]['path']
            shared = includes[p] & includes[other]
            if p != other and any(symbol in headers.get(h, ()) for h in shared):
                row[2] = dst
                meta['edges'].append([i, j, 'C header'])


def ipc(spec, functions, sources, lookup, meta):
    require(type(spec) is list and len(spec) == 7, 'Malformed IPC contract')
    path, name, line, receiver, registration, handler, key = spec
    source = lookup(path, name)
    dest = lookup(receiver, handler)
    require(
        source is not None and dest is not None and re.fullmatch(r'[\w.-]+', key),
        'IPC endpoints not found',
    )
    calls = [j for j, c in enumerate(functions[source]['calls']) if c[0] == line]
    send = ast.parse(sources[path])
    dispatch = ast.parse(sources[receiver])
    require(
        len(calls) == 1
        and any(
            isinstance(n, ast.Call)
            and n.lineno == line
            and n.args
            and isinstance(n.args[0], ast.Constant)
            and n.args[0].value == key
            and dotted(n.func) == functions[source]['calls'][calls[0]][1]
            for n in ast.walk(send)
        )
        and any(
            isinstance(k, ast.Constant)
            and k.lineno == registration
            and k.value == key
            and dotted(v) == 'self.' + handler.split('.')[-1]
            for node in ast.walk(dispatch)
            if isinstance(node, ast.Dict)
            for k, v in zip(node.keys, node.values)
        ),
        'IPC contract does not match source',
    )
    meta['ipc'].append([source, calls[0], dest, registration])
