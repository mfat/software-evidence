"""Public declarations, event handlers and bounded Python class linearization."""

import ast
from functools import lru_cache

from .review_values import dotted


def linearizer(models, resolve):
    @lru_cache(maxsize=16384)
    def order(cls, depth=0):
        if not cls or depth > 12 or cls[0] not in models:
            return
        p, c = cls
        bases = models[p][3].get(c)
        if bases is None or len(bases) > 16:
            return
        direct = [resolve(p, b) for b in bases if b != 'object']
        if len(set(direct)) != len(direct):
            return
        sequences = []
        for base in direct:
            tail = order(base, depth + 1)
            if not tail:
                return
            sequences.append(list(tail))
        sequences.append(direct)
        out = [cls]
        while any(sequences):
            candidate = next(
                (
                    seq[0]
                    for seq in sequences
                    if seq and all(seq[0] not in other[1:] for other in sequences)
                ),
                None,
            )
            if candidate is None or len(out) >= 128:
                return
            out.append(candidate)
            for seq in sequences:
                if seq and seq[0] == candidate:
                    seq.pop(0)
        return tuple(out)

    return order


def imported(model, name):
    aliases, _, blocked, classes, defs = model
    root, _, rest = name.partition('.')
    if root in blocked or root in classes or root in defs or len(aliases.get(root, ())) != 1:
        return ''
    mod, attr = next(iter(aliases[root]))
    return '.'.join(x for x in (mod.replace('/', '.'), attr, rest) if x)


def public(p, tree, models, resolve, lookup, entries):
    aliases, _, blocked, classes, defs = models[p]
    names = {}
    explicit = False
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and any(
            dotted(t) == '__all__'
            for t in (stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target])
        ):
            explicit = True
            names = {}
            if isinstance(stmt.value, (ast.List, ast.Tuple)):
                names = {
                    x.value: x.lineno
                    for x in stmt.value.elts
                    if isinstance(x, ast.Constant)
                    and isinstance(x.value, str)
                    and x.value.isidentifier()
                }
    if not explicit and p.split('/')[-1] == '__init__.py':
        for stmt in tree.body:
            if isinstance(stmt, ast.ImportFrom):
                for a in stmt.names:
                    name = a.asname or a.name
                    if not name.startswith('_'):
                        names[name] = stmt.lineno
            elif isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ) and not stmt.name.startswith('_'):
                names[stmt.name] = stmt.lineno
    for name, line in names.items():
        if name in blocked:
            continue
        dest = resolve(p, name) if name in aliases else (p, name)
        if not dest or dest[0] not in models:
            continue
        path, key = dest
        if key in models[path][2]:
            continue
        if key in models[path][3]:
            targets = [
                k
                for k in models[path][4]
                if k.startswith(key + '.')
                and k.count('.') == 1
                and (not k.split('.')[1].startswith('_') or k.endswith('.__init__'))
            ]
        else:
            targets = [] if explicit and path == p else [key]
        for k in targets:
            idx = lookup(path, k)
            if idx is not None:
                entries.append(['public API', p, line, k, idx])
    for cls, bases in classes.items():
        for base in bases:
            parent = imported(models[p], base)
            methods = {
                'asyncio.Protocol': {
                    'connection_made',
                    'connection_lost',
                    'data_received',
                    'eof_received',
                    'pause_writing',
                    'resume_writing',
                },
                'asyncio.DatagramProtocol': {
                    'datagram_received',
                    'error_received',
                    'connection_made',
                    'connection_lost',
                },
                'socketserver.BaseRequestHandler': {'handle', 'setup', 'finish'},
                'socketserver.StreamRequestHandler': {'handle', 'setup', 'finish'},
                'http.server.BaseHTTPRequestHandler': {
                    'do_' + m for m in ['GET', 'POST', 'PUT', 'DELETE', 'HEAD', 'PATCH', 'OPTIONS']
                },
            }.get(parent, ())
            for name in sorted(methods):
                key = cls + '.' + name
                idx = lookup(p, key)
                if idx is not None:
                    entries.append(['server handler', p, defs[key].lineno, key, idx])


def loop_slot(model, name, args, writes, line):
    root, _, attr = name.partition('.')
    if root in args:
        return
    if root not in writes and imported(model, name) in (
        'asyncio.start_server',
        'asyncio.start_unix_server',
    ):
        return 0
    if len(writes.get(root, ())) != 1:
        return
    ln, node = writes[root][0]
    if ln >= line or not isinstance(node, ast.Call):
        return
    factory = dotted(node.func)
    if factory.split('.')[0] in args | writes.keys():
        return
    if imported(model, factory) in (
        'asyncio.get_running_loop',
        'asyncio.get_event_loop',
        'asyncio.new_event_loop',
    ):
        return {
            'call_later': 1,
            'call_at': 1,
            'add_reader': 1,
            'add_writer': 1,
            'add_signal_handler': 1,
            'run_in_executor': 1,
            'call_soon_threadsafe': 0,
            'create_server': 0,
        }.get(attr)


def c_callbacks(path, text, tokens, words, lookup, entries):
    slots = {
        'uv_listen': (2,),
        'uv_poll_start': (2,),
        'uv_read_start': (1, 2),
        'uv_timer_start': (1,),
        'event_new': (3,),
        'event_assign': (4,),
        'pthread_create': (2,),
        'signal': (1,),
    }
    for i, w in enumerate(words[:-1]):
        if w not in slots or words[i + 1] != '(' or lookup(path, w) is not None:
            continue
        depth = 0
        args = [[]]
        for tok in words[i + 2 : i + 258]:
            if tok == ')' and not depth:
                for pos in slots[w]:
                    if pos >= len(args):
                        continue
                    value = args[pos]
                    if value[:1] == ['&']:
                        value = value[1:]
                    if len(value) == 1 and value[0].isidentifier():
                        dest = lookup(path, value[0])
                        if dest is not None:
                            entries.append(
                                [
                                    'C event callback',
                                    path,
                                    text.count('\n', 0, tokens[i][1]) + 1,
                                    value[0],
                                    dest,
                                ]
                            )
                break
            if tok == ',' and not depth:
                args.append([])
            else:
                depth += int(tok == '(') - int(tok == ')')
                args[-1].append(tok)


def prototypes(words):
    start = depth = 0
    for i, tok in enumerate(words):
        depth += int(tok == '{') - int(tok == '}')
        if tok in (';', '{', '}'):
            seq = words[start:i]
            start = i + 1
            if (
                tok == ';'
                and depth == 0
                and len(seq) >= 4
                and seq[-1] == ')'
                and '(' in seq
                and not {'static', 'typedef', '='}.intersection(seq)
            ):
                j = seq.index('(')
                if j >= 2 and seq[j - 1].isidentifier():
                    yield seq[j - 1]
