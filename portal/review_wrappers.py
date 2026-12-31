"""Bounded single-call wrapper candidates. Preserve the underlying operation identity."""

from collections import defaultdict

from . import c_inventory, py_inventory, review_values


def api(fn, name):
    if not fn['path'].endswith(('.py', '.c', '.h')):
        from .review_ecma import API

        return name in API
    if fn['path'].endswith('.py'):
        return (
            name in py_inventory._KNOWN
            or name in review_values.RULES
            or name
            in {
                'open',
                'io.open',
                'builtins.open',
                'os.open',
                'os.fdopen',
                '__import__',
                'importlib.import_module',
            }
        )
    return name in c_inventory._CALLS or name in c_inventory._OPEN or name in review_values.C_RULES


def discover(functions, effects, limit=4):
    sinks = defaultdict(list)
    for i, (_, _, _, _, _, owner, site, _) in enumerate(effects):
        if owner is not None and site is not None:
            sinks[owner, site].append(i)
    output = []
    for i, fn in enumerate(functions):
        path = []
        current = i
        while len(path) < limit and current not in path:
            target = functions[current]
            if len(target['calls']) != 1:
                break
            path.append(current)
            _, _, nxt = target['calls'][0]
            if nxt is None:
                ids = sinks[current, 0]
                if len(ids) == 1 and api(target, effects[ids[0]][3]):
                    output.append([i, ids[0], path])
                break
            if (current, 0) in sinks:
                break
            current = nxt
    return output
