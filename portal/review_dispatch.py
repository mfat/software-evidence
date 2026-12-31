"""Structural callback registrations. Never publish arbitrary dispatch keys."""

import ast
from collections import defaultdict

from .review_values import dotted


def dispatch_tables(path, models, nodes, lookup, entries):
    tables = defaultdict(list)
    invoked = set()
    for name, fn in models.items():
        cls, sep, member = name.partition('.')
        if not sep or '.' in member or not fn.args.args or fn.args.args[0].arg != 'self':
            continue
        assignments = defaultdict(list)
        calls = defaultdict(list)
        for node in nodes(fn):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                for lhs in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    key = dotted(lhs)
                    if key.startswith('self.') and key.count('.') == 1:
                        tables[cls, key].append(node.value)
                    elif isinstance(lhs, ast.Name):
                        assignments[key].append(node.value)
            if isinstance(node, ast.Call):
                calls[dotted(node.func)].append(node.lineno)
        for var, values in assignments.items():
            value = values[0]
            if len(values) != 1 or not isinstance(value, ast.Call) or len(value.args) != 1:
                continue
            table, _, op = dotted(value.func).rpartition('.')
            if (
                op == 'get'
                and not isinstance(value.args[0], ast.Constant)
                and any(l > value.lineno for l in calls[var])
            ):
                invoked.add((cls, table))
    for cls, key in sorted(invoked):
        values = tables[cls, key]
        if len(values) != 1 or not isinstance(values[0], ast.Dict):
            continue
        mapping = values[0]
        if not all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in mapping.keys):
            continue
        if len({k.value for k in mapping.keys}) != len(mapping.keys):
            continue
        for item, handler in zip(mapping.keys, mapping.values):
            if isinstance(handler, ast.Attribute) and dotted(handler.value) == 'self':
                name = cls + '.' + handler.attr
                target = lookup(path, name)
                if target is not None:
                    entries.append(['dispatch table', path, item.lineno, name, target])


def c_registrations(path, text, tokens, words, lookup, entries):
    def register(j, name, kind):
        dest = lookup(path, name)
        if dest is not None:
            entries.append([kind, path, text.count('\n', 0, tokens[j][1]) + 1, name, dest])

    used = set()
    for j, w in enumerate(words):
        if w == 'g_action_map_add_action_entries' and words[j + 1 : j + 2] == ['(']:
            depth = 0
            for k in range(j + 2, min(j + 50, len(words) - 2)):
                if words[k] == '(':
                    depth += 1
                elif words[k] == ')':
                    depth -= 1
                    if depth < 0:
                        break
                elif words[k] == ',' and depth == 0:
                    if words[k + 2] == ',':
                        used.add(words[k + 1])
                    break
    for j, w in enumerate(words[:-6]):
        if (
            w
            in {
                'G_DEFINE_TYPE',
                'G_DEFINE_FINAL_TYPE',
                'G_DEFINE_TYPE_WITH_PRIVATE',
                'G_DEFINE_TYPE_WITH_CODE',
            }
            and words[j + 1] == '('
            and words[j + 3] == ','
            and words[j + 5] == ','
        ):
            for suffix in ('_init', '_class_init'):
                register(j, words[j + 4] + suffix, 'GObject initialization')
        if (
            w == 'GActionEntry'
            and words[j + 1] in used
            and words[j + 2 : j + 6] == ['[', ']', '=', '{']
        ):
            depth = 1
            for k in range(j + 6, len(words) - 3):
                if words[k] == '{':
                    depth += 1
                elif words[k] == '}':
                    depth -= 1
                    if not depth:
                        break
                elif depth == 2 and words[k : k + 3] == ['.', 'activate', '=']:
                    register(k, words[k + 3], 'GAction registration')


def helper_receivers(functions, events, models, scopes, method, meta, resolve):
    """Propagate consistent receivers across positional and keyword helper calls."""
    params = {}
    for i in scopes:
        fn = functions[i]
        if '.' in fn['name']:
            continue
        node = models[fn['path']][4][fn['name']]
        if node.decorator_list:
            continue
        params[i] = [a.arg for a in node.args.posonlyargs + node.args.args]
    sources = defaultdict(list)
    event_owner = {}
    for i, (cls, local, writes, types, calls, args, declared) in scopes.items():
        fn = functions[i]
        for j, (line, name, k) in enumerate(fn['calls']):
            span = fn['spans'][j]
            key = (line, *span)
            if i in params:
                event_owner[fn['path'], key] = i
            if k not in params:
                continue
            call = calls.get(key)
            for slot, arg in enumerate(params[k]):
                src = None
                if (
                    call
                    and not any(isinstance(v, ast.Starred) for v in call.args)
                    and all(kw.arg for kw in call.keywords)
                ):
                    value = (
                        call.args[slot]
                        if slot < len(call.args)
                        else next((kw.value for kw in call.keywords if kw.arg == arg), None)
                    )
                    if isinstance(value, ast.Call):
                        name = dotted(value.func)
                        base = name.split('.')[0]
                        if base not in args | writes.keys() | declared.keys() | local.keys():
                            dest = resolve(fn['path'], name)
                            if dest and dest[0] in models and dest[1] in models[dest[0]][3]:
                                src = dest
                    if isinstance(value, ast.Name) and value.id in types and types[value.id][0] < line:
                        src = types[value.id][1]
                    if (
                        isinstance(value, ast.Name)
                        and value.id not in writes
                        and value.id not in local
                        and value.id not in declared
                    ):
                        if (
                            value.id == 'self'
                            and cls
                            and fn['name'].count('.') == 1
                            and 'self' in args
                            and models[fn['path']][4][fn['name']].args.args
                            and models[fn['path']][4][fn['name']].args.args[0].arg == 'self'
                            and not any(
                                dotted(d) in ('classmethod', 'staticmethod')
                                for d in models[fn['path']][4][fn['name']].decorator_list
                            )
                        ):
                            src = (fn['path'], cls)
                        elif src is None and value.id in params.get(i, ()):
                            src = (i, value.id)
                sources[k, arg].append(src)
    known = {}
    for _ in range(4):
        found = {}
        for key, rows in sources.items():
            if key in known:
                continue
            values = {known.get(row) if row and isinstance(row[0], int) else row for row in rows}
            if len(values) == 1 and None not in values:
                found[key] = next(iter(values))
        known.update(found)
        if not found:
            break

    def receiver(i, name):
        base, _, attr = name.partition('.')
        if not attr or '.' in attr or (i, base) not in known:
            return
        scope = scopes[i]
        if base not in scope[1] and base not in scope[2] and base not in scope[6]:
            return method(known[i, base], attr)

    for i in params:
        for j, row in enumerate(functions[i]['calls']):
            if row[2] is None:
                dest = receiver(i, row[1])
                if dest is not None:
                    row[2] = dest
                    meta['edges'].append([i, j, 'helper parameter'])
    for ev in events:
        if ev['target'] is None and ev['span']:
            i = event_owner.get((ev['path'], (ev['line'], *ev['span'])))
            if i is not None:
                call = scopes[i][4].get((ev['line'], *ev['span']))
                if call and any(dotted(arg) == ev['callback'] for arg in call.args):
                    ev['target'] = receiver(i, ev['callback'])
