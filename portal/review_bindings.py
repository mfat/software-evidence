"""Static adapter hints. Never inspect a live receiver or import target code."""

import ast
import re
import tomllib
from collections import defaultdict


def module(path, name, level):
    parts = path.split('/')[:-1]
    if level > len(parts):
        return ''
    prefix = parts[: len(parts) - level + 1] if level else []
    return '/'.join(prefix + (name.split('.') if name else []))


def imports(node, path, blocked):
    result = {}
    for stmt in node.body:
        if not isinstance(stmt, (ast.Import, ast.ImportFrom)):
            continue
        for a in stmt.names:
            if isinstance(stmt, ast.Import):
                name = a.asname or a.name.split('.')[0]
                value = (
                    (a.asname or a.name),
                    a.name.replace('.', '/'),
                    None,
                    stmt.lineno,
                )
            else:
                name = a.asname or a.name
                base = module(path, stmt.module, stmt.level)
                value = (name, base, a.name, stmt.lineno)
            if name in result or not value[1] or name == '*':
                blocked.add(name)
            else:
                result[name] = value
    return result


def lookup(imported, symbol, line, exports):
    prefix, base, member, declared = imported
    if declared >= line or not exports:
        return
    if symbol == prefix and member:
        return exports.get((base + '.py', member))
    if symbol.startswith(prefix + '.'):
        name = symbol[len(prefix) + 1 :]
        path = base + ('/' + member if member else '')
        return exports.get((path + '.py', name))


def main_guard(stmt):
    return (
        isinstance(stmt, ast.If)
        and isinstance(stmt.test, ast.Compare)
        and isinstance(stmt.test.left, ast.Name)
        and stmt.test.left.id == '__name__'
        and len(stmt.test.ops) == 1
        and isinstance(stmt.test.ops[0], ast.Eq)
        and isinstance(stmt.test.comparators[0], ast.Constant)
        and stmt.test.comparators[0].value == '__main__'
    )


def scripts(raw):
    try:
        table = tomllib.loads(raw.decode()).get('project', {})
        for section in ('scripts', 'gui-scripts', 'entry-points'):
            groups = table.get(section, {})
            for group in groups.values() if section == 'entry-points' else [groups]:
                for name, value in group.items():
                    if (
                        isinstance(value, str)
                        and re.fullmatch(r'[\w.]+:\w+', value)
                        and re.fullmatch(r'[\w.-]{1,100}', name)
                    ):
                        mod, fn = value.split(':')
                        yield (section, name, mod.replace('.', '/') + '.py', fn)
    except (ValueError, AttributeError, RecursionError):
        return


def exports(units, selected, roots):
    candidates = defaultdict(list)
    for unit, offset in units:
        path = unit.path
        blocked = unit.shadowed.get(id(None), ())
        if not path.endswith('.py') or '*' in blocked:
            continue
        paths = {path}
        for root in roots:
            if path.startswith(root + '/'):
                paths.add(path[len(root) + 1 :])
        paths.update(
            key.removesuffix('/__init__.py') + '.py'
            for key in list(paths)
            if key.endswith('/__init__.py') and key.removesuffix('/__init__.py') + '.py' not in selected
        )
        if path[:-3] + '/__init__.py' in selected:
            continue
        for i, fn in enumerate(unit.functions, offset):
            name = fn['name']
            if '.' not in name and name not in blocked:
                for key in paths:
                    candidates[key, name].append(i)
    return {key: v[0] for key, v in candidates.items() if len(v) == 1}


def instances(fn, classes):
    """Only direct local constructors with one binding and no rebinding."""
    names = [name for name, _, _ in classes]
    parameters = {arg.arg for arg in (*fn.args.args, *fn.args.posonlyargs, *fn.args.kwonlyargs)}
    stores = defaultdict(int)
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            stores[node.id] += 1
        elif isinstance(node, (ast.Global, ast.Nonlocal, ast.Import, ast.ImportFrom)):
            return {}
    result = {}
    for stmt in fn.body:
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and isinstance(stmt.value, ast.Call)
            and isinstance(stmt.value.func, ast.Name)
            and names.count(stmt.value.func.id) == 1
            and stmt.value.func.id not in parameters
            and not stores[stmt.value.func.id]
            and stores[stmt.targets[0].id] == 1
        ):
            result[stmt.targets[0].id] = (stmt.value.func.id, stmt.lineno)
    return result


def dependencies(path, raw):
    """Expose package identifiers only. Omit URLs, markers, versions and command options."""
    names = set()
    try:
        text = raw.decode('utf-8')
        if path.endswith('pyproject.toml'):
            items = tomllib.loads(text).get('project', {}).get('dependencies', [])
        elif path.endswith('requirements.txt'):
            items = text.splitlines()
        else:
            return None
        if not isinstance(items, list):
            return None
        omitted = 0
        for item in items:
            hit = (
                re.fullmatch(
                    r'([a-zA-Z0-9][a-zA-Z0-9._-]{0,99})(?:\[[^]]+\])?(?:\s*[;=<>!~].*)?', item.strip()
                )
                if isinstance(item, str)
                else None
            )
            if hit:
                names.add(hit[1].lower().replace('_', '-'))
            elif item and not str(item).strip().startswith('#'):
                omitted += 1
        return [sorted(names), omitted]
    except (ValueError, AttributeError, RecursionError):
        return None
