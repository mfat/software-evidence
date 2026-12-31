"""Source navigation hints. Never import the target or publish arbitrary string literals."""

import ast
import re
import warnings
from bisect import bisect_right
from collections import defaultdict

from . import c_inventory, inventory_git
from .core import encode, sha

EVENTS = {
    'clicked',
    'activate',
    'activated',
    'triggered',
    'toggled',
    'pressed',
    'released',
    'row-activated',
    'button-clicked',
    'changed',
    'value-changed',
    'state-set',
    'accepted',
}
MANIFESTS = {
    'pyproject.toml',
    'requirements.txt',
    'Pipfile',
    'Pipfile.lock',
    'poetry.lock',
    'uv.lock',
    'package.json',
    'package-lock.json',
    'meson.build',
    'CMakeLists.txt',
    'Cargo.toml',
    'Cargo.lock',
    'go.mod',
    'setup.cfg',
    'setup.py',
}
IGNORED = {'.venv', 'venv', 'node_modules', '__pycache__'}


def _extra(path):
    parts = path.split('/')
    base = parts[-1]
    return not IGNORED.intersection(parts) and (
        base in MANIFESTS
        or (
            base.endswith(('.py', '.c', '.h'))
            and (
                {'test', 'tests'}.intersection(parts[:-1])
                or base.startswith(('test_', 'test-'))
                or base.endswith(('_test.py', '_test.c', '-test.c'))
            )
        )
    )


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _name(node.value)
        return parent + '.' + node.attr if parent else ''
    return ''


def _event(call):
    if (
        isinstance(call.func, ast.Name)
        and call.func.id in ('_add_action', 'add_action')
        and len(call.args) >= 2
    ):
        return 'action', call.func.id, _name(call.args[1]) or 'dynamic'
    if not isinstance(call.func, ast.Attribute) or not call.args:
        return
    receiver, method = call.func.value, call.func.attr
    if method == 'connect':
        if isinstance(receiver, ast.Attribute) and receiver.attr in EVENTS:
            signal, control, callback = receiver.attr, receiver.value, call.args[0]
        elif (
            len(call.args) >= 2 and isinstance(call.args[0], ast.Constant) and call.args[0].value in EVENTS
        ):
            signal, control, callback = call.args[0].value, receiver, call.args[1]
        else:
            return
    elif method in ('add_action', 'addAction') and len(call.args) >= 2:
        signal, control, callback = 'action', receiver, call.args[1]
    else:
        return
    if isinstance(callback, ast.Lambda) and isinstance(callback.body, ast.Call):
        callback = callback.body.func
    return signal, _name(control) or 'dynamic', _name(callback) or 'dynamic'


class _Bindings(ast.NodeVisitor):
    """Conservative bindings in one lexical scope, including later writes."""

    def __init__(self, node):
        self.blocked = set()
        self.imports = {}
        self.direct = set(node.body)
        self.nested = set()
        for stmt in node.body:
            self.visit(stmt)
        self.blocked.update(self.nested & self.imports.keys())

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.blocked.add(node.id)

    def visit_FunctionDef(self, node):
        self.nested.add(node.name)
        if node not in self.direct:
            self.blocked.add(node.name)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.blocked.add(node.name)

    def visit_Import(self, node):
        self.blocked.update(a.asname or a.name.split('.')[0] for a in node.names)

    def visit_ImportFrom(self, node):
        for alias in node.names:
            key = alias.asname or alias.name
            if (node not in self.direct or node.level or not node.module or '.' in node.module
                    or key in self.imports or key == '*'):
                self.blocked.add(key)
            else:
                self.imports[key] = (node.module + '.py', alias.name, node.lineno)

    def visit_Global(self, node):
        self.blocked.update(node.names)

    visit_Nonlocal = visit_Global

    def visit_ExceptHandler(self, node):
        if node.name:
            self.blocked.add(node.name)
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name:
            self.blocked.add(node.name)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        if node.rest:
            self.blocked.add(node.rest)
        self.generic_visit(node)

    def visit_Call(self, node):
        if _name(node.func) in ('exec', 'globals', 'locals', 'vars'):
            self.blocked.add('*')
        self.generic_visit(node)


def event_id(commit, event):
    return 'event-v1-' + sha(encode([commit, event['path'], event['line'], event['span'],
                                   event['signal'], event['control'], event['callback'], event['target']]))


class _Python(ast.NodeVisitor):
    """Record lexical call sites. A nested definition is its own body."""

    def __init__(self, path, test=False):
        self.path, self.test = path, test
        self.functions, self.events, self.refs, self.skips = [], [], [], []
        self.scope, self.current, self.skipped = [], None, False
        self.shadowed = {}
        self.imports = {}
        self.closures = {}
        self.invalid_receivers = {}

    def visit_Module(self, node):
        if not self.test:
            bindings = _Bindings(node)
            self.shadowed[id(None)] = bindings.blocked
            self.imports[id(None)] = bindings.imports
        self.generic_visit(node)

    def _scope(self, node, function):
        prior, skipped = self.current, self.skipped
        self.scope.append(node.name)
        name = '.'.join(self.scope)
        self.current = None
        if self.test:
            for dec in node.decorator_list:
                label = _name(dec.func if isinstance(dec, ast.Call) else dec).split('.')[-1]
                if label in ('skip', 'skipIf', 'skipUnless', 'skipif', 'xfail', 'expectedFailure'):
                    self.skipped = True
                    self.skips.append([dec.lineno, label])
        if function:
            self.current = {
                'path': self.path,
                'name': name,
                'line': node.lineno,
                'end': node.end_lineno,
                'calls': [],
            }
            if not self.test:
                args = node.args
                self.shadowed[id(self.current)] = {
                    arg.arg
                    for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
                    if arg
                }
                bindings = _Bindings(node)
                parent = id(prior)
                key = id(self.current)
                self.invalid_receivers[key] = (bindings.blocked | bindings.imports.keys()
                                               | bindings.nested) & {'self', 'cls'}
                self.shadowed[key].update(bindings.blocked | self.shadowed.get(parent, set()))
                self.shadowed[key].update(self.closures.get(parent, set()))
                self.closures[key] = self.closures.get(parent, set()) | bindings.nested
                self.imports[key] = {**self.imports.get(parent, {}), **bindings.imports}
                self.current['spans'] = []
                body = node.body
                if ast.get_docstring(node, clean=False) is not None:
                    body = body[1:]
                if len(body) >= 3 and node.end_lineno - node.lineno >= 4:
                    self.current['body'] = sha(ast.dump(ast.Module(body=body, type_ignores=[])).encode())
                self.functions.append(self.current)
        for stmt in node.body:
            self.visit(stmt)
        self.scope.pop()
        self.current, self.skipped = prior, skipped

    def visit_ClassDef(self, node):
        self._scope(node, False)

    def visit_FunctionDef(self, node):
        self._scope(node, True)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        # A lambda's body does not execute when its containing function registers it.
        if self.test:
            self.generic_visit(node)

    def visit_Name(self, node):
        if self.current and not self.test and isinstance(node.ctx, (ast.Store, ast.Del)):
            self.shadowed[id(self.current)].add(node.id)

    def visit_Call(self, node):
        symbol = _name(node.func) or 'dynamic'
        if self.test:
            if symbol in ('pytest.skip', 'pytest.xfail', 'self.skipTest'):
                self.skips.append([node.lineno, symbol])
            if self.current and symbol != 'dynamic':
                self.refs.append((symbol.split('.')[-1], node.lineno, self.current['name'], self.skipped))
        else:
            span = [node.col_offset, node.end_lineno, node.end_col_offset]
            event = _event(node)
            if event and any(isinstance(arg, ast.Lambda) and isinstance(arg.body, ast.Call)
                             and isinstance(arg.body.func, ast.Name)
                             and arg.body.func.id in {p.arg for p in (*arg.args.posonlyargs,
                                                                      *arg.args.args, *arg.args.kwonlyargs)}
                             for arg in node.args):
                event = (*event[:2], 'dynamic')
            if event:
                self.events.append((node.lineno, *event, self.current, span))
            if self.current:
                self.current['spans'].append(span)
                self.current['calls'].append([node.lineno, symbol, None])
        self.generic_visit(node)


def _c(path, text, test):
    """Reuse the scanner's C tokenizer and top-level definition heuristic."""
    result = _Python(path, test)
    tokens = list(c_inventory._tokens(text))
    words = [v for v, _ in tokens]
    lines = [0] + [m.end() for m in re.finditer('\n', text)]

    def line(i):
        return bisect_right(lines, tokens[i][1])

    stack, pairs, depth, fn = [], {}, 0, None
    closing = {}

    def column(i):
        return len(text[lines[line(i) - 1]:tokens[i][1]].encode())

    for i, word in enumerate(words):
        if word == '(':
            stack.append(i)
        elif word == ')' and stack:
            closing[stack.pop()] = i
    stack.clear()
    for i, word in enumerate(words):
        if word == '(':
            stack.append(i)
        elif word == ')' and stack:
            pairs[i] = stack.pop()
        elif word == '{':
            if not depth:
                name = c_inventory._scope(words, i - 1, pairs)
                if name and i - 1 in pairs:
                    start = pairs[i - 1] - 1
                    fn = {'path': path, 'name': name, 'line': line(start), 'calls': [], 'spans': []}
                    begin = i
            depth += 1
        elif word == '}':
            depth = max(0, depth - 1)
            if not depth and fn:
                fn['end'] = line(i)
                if i - begin >= 24 and fn['end'] - fn['line'] >= 4:
                    fn['body'] = sha(encode(words[begin : i + 1]))
                result.functions.append(fn)
                fn = None
        elif (
            fn
            and word.isidentifier()
            and i + 1 < len(words)
            and words[i + 1] == '('
            and word
            not in ('if', 'switch', 'while', 'for', 'sizeof', 'return', 'typeof', '_Alignof', 'G_CALLBACK')
        ):
            if test:
                result.refs.append((word, line(i), fn['name'], False))
                continue
            end = closing.get(i + 1)
            span = [column(i), line(end), column(end) + 1] if end is not None else None
            fn['spans'].append(span)
            member = words[i - 1] in ('.', '->')
            fn['calls'].append([line(i), 'dynamic' if member else word, None])
            if word in ('g_signal_connect', 'g_signal_connect_object', 'g_signal_connect_swapped'):
                # Only simple identifiers or member chains before the first comma.
                j = i + 2
                while j < len(words) and (words[j].isidentifier() or words[j] in ('.', '->')):
                    j += 1
                if j + 3 >= len(words) or words[j] != ',' or words[j + 2] != ',':
                    continue
                signal = words[j + 1][1:-1]
                if signal not in EVENTS or words[j + 1] != '"' + signal + '"':
                    continue
                callback = 'dynamic'
                if (
                    words[j + 3 : j + 5] == ['G_CALLBACK', '(']
                    and words[j + 6 : j + 8] == [')', ',']
                    and words[j + 5].isidentifier()
                ):
                    callback = words[j + 5]
                result.events.append((line(i), signal, ''.join(words[i + 2 : j]), callback, fn, span))
    return result


def _parse(path, raw, test=False):
    try:
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        if '\r' in text:
            return
        if path.endswith('.py'):
            result = _Python(path, test)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                result.visit(ast.parse(text))
            return result
        return _c(path, text, test)
    except (UnicodeError, SyntaxError, RecursionError, ValueError, OverflowError):
        return


def _link(functions, events, start, unit, exports=None):
    """Link local spellings and selected direct imports. Never guess by project-wide name."""
    definitions = defaultdict(list)
    for i, fn in enumerate(unit.functions, start):
        definitions[fn['name']].append(i)

    def target(symbol, caller, line):
        blocked = unit.shadowed.get(id(caller), ())
        if '*' in blocked or symbol in blocked:
            return
        imported = unit.imports.get(id(caller), {}).get(symbol)
        if imported:
            path, name, declared = imported
            if exports and declared < line and path != unit.path:
                return exports.get((path, name))
            return
        if symbol == 'dynamic':
            return
        if symbol.startswith(('self.', 'cls.')) and caller:
            if symbol.split('.')[0] in unit.invalid_receivers.get(id(caller), ()):
                return
            prefix = caller['name'].rpartition('.')[0]
            if not prefix:
                return
            symbol = prefix + '.' + symbol.split('.', 1)[1]
        elif '.' in symbol:
            return
        elif caller and caller['name'] + '.' + symbol in definitions:
            symbol = caller['name'] + '.' + symbol
        match = definitions.get(symbol, [])
        return match[0] if len(match) == 1 else None

    for fn in unit.functions:
        for call in fn['calls']:
            call[2] = target(call[1], fn, call[0])
        functions.append(fn)
    for line, signal, control, symbol, caller, span in unit.events:
        events.append(
            {
                'path': unit.path,
                'line': line,
                'signal': signal,
                'control': control,
                'callback': symbol,
                'target': target(symbol, caller, line),
                'span': span,
            }
        )


def scan(root, report):
    release = report['release']
    selected = {f['path'] for f in release['files'] if not f['skip'] and not _extra(f['path'])}
    functions, events, tests, manifests, skipped, markers = [], [], [], [], [], []
    groups, references, lengths = defaultdict(list), defaultdict(list), {}
    names = set()
    units, exports = [], {}
    offset = 0
    for path, _, raw, reason in inventory_git.selected_files(
        root, release['commit'], (), selected.__contains__
    ):
        unit = None if reason else _parse(path, raw)
        if unit is None:
            skipped.append(path)
            continue
        lengths[path] = raw.count(b'\n') + int(not raw.endswith(b'\n'))
        units.append(unit)
        blocked = unit.shadowed.get(id(None), ())
        if ('/' not in path and path.endswith('.py') and '*' not in blocked
                and path[:-3] + '/__init__.py' not in selected):
            for i, fn in enumerate(unit.functions, offset):
                name = fn['name']
                if '.' not in name and name not in blocked:
                    key = (path, name)
                    exports[key] = None if key in exports else i
        offset += len(unit.functions)
    for unit in units:
        _link(functions, events, len(functions), unit, exports)
    for event in events:
        event['id'] = event_id(release['commit'], event)
    for i, fn in enumerate(functions):
        names.add(fn['name'].split('.')[-1])
        if 'body' in fn:
            groups[fn.pop('body')].append(i)
    for path, blob, raw, reason in inventory_git.selected_files(root, release['commit'], (), _extra):
        if path.rsplit('/', 1)[-1] in MANIFESTS:
            manifests.append({'path': path, 'blob': blob, 'skip': reason})
            continue
        unit = None if reason else _parse(path, raw, test=True)
        if unit is None:
            skipped.append(path)
            continue
        for symbol, line, name, disabled in unit.refs:
            if symbol in names:
                references[symbol].append([len(tests), line, name, disabled])
        markers.extend([len(tests), line, label] for line, label in unit.skips)
        tests.append({'path': path, 'blob': blob})
    changes = {'added': [], 'removed': [], 'modified': []}
    head = report['snapshot']['commit']
    if head != release['commit']:

        def test_files(commit):
            return {
                path: blob
                for path, blob, _, _ in inventory_git._selected_entries(root, commit, (), _extra)
                if path.rsplit('/', 1)[-1] not in MANIFESTS
            }

        before, after = test_files(release['commit']), test_files(head)
        changes = {
            'added': sorted(after.keys() - before.keys()),
            'removed': sorted(before.keys() - after.keys()),
            'modified': sorted(k for k in before.keys() & after.keys() if before[k] != after[k]),
        }
    return {
        'functions': functions,
        'events': events,
        'tests': tests,
        'references': dict(references),
        'test_changes': changes,
        'lengths': lengths,
        'duplicates': [ids for ids in groups.values() if len(ids) > 1],
        'skipped': skipped,
        'manifests': manifests,
        'markers': markers,
    }
