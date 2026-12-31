"""Source navigation hints. Never import the target or publish arbitrary string literals."""

import ast
import re
import warnings
from bisect import bisect_right
from collections import defaultdict

from . import (
    c_inventory,
    frameworks,
    inventory_git,
    language_adapters,
    review_bindings,
    review_access,
    review_values,
)
from .core import encode, sha

EVENTS = {
    'response',
    'closed',
    'enter',
    'leave',
    'motion',
    'map',
    'unmap',
    'drag-begin',
    'drag-end',
    'prepare',
    'setup',
    'bind',
    'entry-activated',
    'scroll',
    'context-menu',
    'load-changed',
    'notify::property',
    'changed::key',
    'stop-search',
    'send',
    'failed',
    'done',
    'progress',
    'currentRowChanged',
    'customContextMenuRequested',
    'currentChanged',
    'aboutToQuit',
    'itemActivated',
    'itemSelectionChanged',
    'ready',
    'succeeded',
    'loaded',
    'ended',
    'clicked',
    'shutdown',
    'startup',
    'close-request',
    'destroy',
    'window-added',
    'window-removed',
    'selection-changed',
    'notify::selected',
    'key-pressed',
    'drop',
    'textChanged',
    'currentIndexChanged',
    'returnPressed',
    'itemClicked',
    'doubleClicked',
    'stateChanged',
    'valueChanged',
    'editingFinished',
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
    'timeout',
    'finished',
    'rejected',
    'scheduled',
    'thread',
    'search-changed',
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
            base.endswith(language_adapters.EXTENSIONS)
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


def _signal(value):
    if not isinstance(value, str):
        return
    if value in EVENTS:
        return value
    if re.fullmatch(r'(notify|changed)::[A-Za-z][A-Za-z0-9_-]*', value):
        return 'notify::property' if value.startswith('notify') else 'changed::key'


def _event(call):
    name = _name(call.func)
    if name in ('GLib.timeout_add', 'GLib.idle_add', 'QTimer.singleShot'):
        pos = 0 if name == 'GLib.idle_add' else 1
        if len(call.args) > pos:
            return 'scheduled', name, _name(call.args[pos]) or 'dynamic'
    if name in ('Thread', 'threading.Thread'):
        for kw in call.keywords:
            if kw.arg == 'target':
                return 'thread', name, _name(kw.value) or 'dynamic'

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
            len(call.args) >= 2
            and isinstance(call.args[0], ast.Constant)
            and _signal(call.args[0].value)
        ):
            signal, control, callback = _signal(call.args[0].value), receiver, call.args[1]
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

    def __init__(self, node, path):
        self.blocked = set()
        self.imports = review_bindings.imports(node, path, self.blocked)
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
        if node not in self.direct:
            self.blocked.update(a.asname or a.name.split('.')[0] for a in node.names)

    visit_ImportFrom = visit_Import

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
    return 'event-v1-' + sha(
        encode(
            [
                commit,
                event['path'],
                event['line'],
                event['span'],
                event['signal'],
                event['control'],
                event['callback'],
                event['target'],
            ]
        )
    )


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
        self.frameworks = []
        self.roots = []
        self.entries = []
        self.classes = []
        self.values = []
        self.control = []
        self.guards = []
        self.extra = []
        self.instances = {}

    def visit_Module(self, node):
        if not self.test:
            bindings = _Bindings(node, self.path)
            self.shadowed[id(None)] = bindings.blocked
            self.imports[id(None)] = bindings.imports
            for statement in node.body:
                if (
                    isinstance(statement, ast.Assign)
                    and len(statement.targets) == 1
                    and _name(statement.targets[0]) == '__all__'
                    and isinstance(statement.value, (ast.List, ast.Tuple))
                ):
                    # Only publish names already visible as declarations.
                    for item in statement.value.elts:
                        if (
                            isinstance(item, ast.Constant)
                            and isinstance(item.value, str)
                            and item.value in bindings.nested
                        ):
                            self.roots.append(('declared public API', item.value, item.lineno))
                if review_bindings.main_guard(statement):
                    for step in statement.body:
                        if (
                            isinstance(step, ast.Raise)
                            and isinstance(step.exc, ast.Call)
                            and _name(step.exc.func) == 'SystemExit'
                            and len(step.exc.args) == 1
                            and isinstance(step.exc.args[0], ast.Call)
                            and 'SystemExit' not in bindings.blocked
                            and 'SystemExit' not in bindings.nested
                            and 'SystemExit' not in bindings.imports
                        ):
                            inner = step.exc.args[0]
                            self.roots.append(
                                ('main guard', _name(inner.func) or 'dynamic', inner.lineno)
                            )
                        if isinstance(step, ast.Expr) and isinstance(step.value, ast.Call):
                            call = step.value
                            if (
                                _name(call.func) == 'sys.exit'
                                and call.args
                                and isinstance(call.args[0], ast.Call)
                            ):
                                call = call.args[0]
                            self.roots.append(
                                (
                                    'main guard',
                                    _name(call.func) or 'dynamic',
                                    call.lineno,
                                )
                            )
            frameworks.python(node, self)
        self.generic_visit(node)

    def _scope(self, node, function):
        prior, skipped = self.current, self.skipped
        self.scope.append(node.name)
        name = '.'.join(self.scope)
        self.current = None
        if self.test:
            for dec in node.decorator_list:
                label = _name(dec.func if isinstance(dec, ast.Call) else dec).split('.')[-1]
                if label in (
                    'skip',
                    'skipIf',
                    'skipUnless',
                    'skipif',
                    'xfail',
                    'expectedFailure',
                ):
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
                    for arg in [
                        *args.posonlyargs,
                        *args.args,
                        *args.kwonlyargs,
                        args.vararg,
                        args.kwarg,
                    ]
                    if arg
                }
                bindings = _Bindings(node, self.path)
                parent = id(prior)
                key = id(self.current)
                self.invalid_receivers[key] = (
                    bindings.blocked | bindings.imports.keys() | bindings.nested
                ) & {'self', 'cls'}
                self.shadowed[key].update(bindings.blocked | self.shadowed.get(parent, set()))
                self.shadowed[key].update(self.closures.get(parent, set()))
                self.closures[key] = self.closures.get(parent, set()) | bindings.nested
                self.imports[key] = {**self.imports.get(parent, {}), **bindings.imports}
                self.current['spans'] = []
                self.instances[id(self.current)] = review_bindings.instances(node, self.classes)
                body = node.body
                if ast.get_docstring(node, clean=False) is not None:
                    body = body[1:]
                if len(body) >= 3 and node.end_lineno - node.lineno >= 4:
                    self.current['body'] = sha(
                        ast.dump(ast.Module(body=body, type_ignores=[])).encode()
                    )
                self.functions.append(self.current)
        for stmt in node.body:
            self.visit(stmt)
        self.scope.pop()
        self.current, self.skipped = prior, skipped

    def visit_ClassDef(self, node):
        self.classes.append([node.name, node.lineno, node.end_lineno])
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
                self.refs.append(
                    (
                        symbol.split('.')[-1],
                        node.lineno,
                        self.current['name'],
                        self.skipped,
                    )
                )
        else:
            span = [node.col_offset, node.end_lineno, node.end_col_offset]
            event = _event(node)
            if event and any(
                isinstance(arg, ast.Lambda)
                and isinstance(arg.body, ast.Call)
                and isinstance(arg.body.func, ast.Name)
                and arg.body.func.id
                in {
                    p.arg
                    for p in (
                        *arg.args.posonlyargs,
                        *arg.args.args,
                        *arg.args.kwonlyargs,
                    )
                }
                for arg in node.args
            ):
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
        return len(text[lines[line(i) - 1] : tokens[i][1]].encode())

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
                    fn = {
                        'path': path,
                        'name': name,
                        'line': line(start),
                        'calls': [],
                        'spans': [],
                    }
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
            not in (
                'if',
                'switch',
                'while',
                'for',
                'sizeof',
                'return',
                'typeof',
                '_Alignof',
                'G_CALLBACK',
            )
        ):
            if test:
                result.refs.append((word, line(i), fn['name'], False))
                continue
            end = closing.get(i + 1)
            span = [column(i), line(end), column(end) + 1] if end is not None else None
            fn['spans'].append(span)
            member = words[i - 1] in ('.', '->')
            fn['calls'].append([line(i), 'dynamic' if member else word, None])
            if word in (
                'g_signal_connect',
                'g_signal_connect_object',
                'g_signal_connect_swapped',
            ):
                # Only simple identifiers or member chains before the first comma.
                j = i + 2
                while j < len(words) and (words[j].isidentifier() or words[j] in ('.', '->')):
                    j += 1
                if j + 3 >= len(words) or words[j] != ',' or words[j + 2] != ',':
                    continue
                signal = words[j + 1][1:-1]
                if not _signal(signal) or words[j + 1] != '"' + signal + '"':
                    continue
                callback = 'dynamic'
                if (
                    words[j + 3 : j + 5] == ['G_CALLBACK', '(']
                    and words[j + 6 : j + 8] == [')', ',']
                    and words[j + 5].isidentifier()
                ):
                    callback = words[j + 5]
                result.events.append(
                    (line(i), _signal(signal), ''.join(words[i + 2 : j]), callback, fn, span)
                )
    return result


def _parse(path, raw, test=False):
    try:
        text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        if '\r' in text:
            return
        lang = language_adapters.adapter(path)
        if not lang:
            return
        if lang.review_parser == 'ecma' and not test:
            result = _Python(path)
            lang.inventory.scan(path, text, result)
            return result
        if lang.review_parser == 'ast':
            result = _Python(path, test)
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                tree = ast.parse(text)
                result.visit(tree)
                if not test:
                    result.control = review_values.control_edges(tree)
                    result.values, result.guards, result.extra = review_values.analyze(tree)
            return result
        if lang.review_parser == 'c_tokens':
            result = _c(path, text, test)
            result.frameworks = frameworks.headers(text)
            return result
    except (ImportError, UnicodeError, SyntaxError, RecursionError, ValueError, OverflowError):
        return


def _link(functions, events, start, unit, exports=None):
    """Link local spellings and selected direct imports. Never guess by project-wide name."""
    definitions = defaultdict(list)
    for i, fn in enumerate(unit.functions, start):
        if 'accessor' in fn:
            cls, _, prop = fn['name'].rpartition('.')
            definitions[cls + '.' + fn['accessor'] + ':' + prop].append(i)

        else:
            definitions[fn['name']].append(i)

    def target(symbol, caller, line):
        if caller and symbol.startswith(('this.get:', 'this.set:')):
            hits = definitions.get(caller['name'].rpartition('.')[0] + symbol[4:], [])
            return hits[0] if len(hits) == 1 else None
        blocked = unit.shadowed.get(id(caller), ())
        root = symbol.split('.')[0]
        instance = unit.instances.get(id(caller), {}).get(root)
        if instance and symbol.count('.') == 1 and line > instance[1] and '*' not in blocked:
            match = definitions.get(instance[0] + '.' + symbol.split('.')[1], [])
            return match[0] if len(match) == 1 else None
        if '*' in blocked or symbol in blocked or (root in blocked and root not in ('self', 'cls')):
            return
        imported = unit.imports.get(id(caller), {}).get(root)
        if imported:
            return review_bindings.lookup(imported, symbol, line, exports)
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

    for kind, symbol, line in unit.roots:
        if kind == 'module API' and isinstance(symbol, tuple):
            label, offset = symbol
            unit.entries.append([kind, unit.path, line, label, start + offset])
            continue
        unit.entries.append(
            [
                kind,
                unit.path,
                line,
                symbol,
                definitions[symbol][0]
                if kind in ('module API', 'event callback') and len(definitions[symbol]) == 1
                else target(symbol, None, line),
            ]
        )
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


def scan(root, report, contracts=()):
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
        if path.endswith('.c'):
            for fn in unit.functions:
                for (line, name, _), span in zip(fn['calls'], fn['spans']):
                    if span and name in review_values.C_RULES:
                        unit.extra.append([line, span[0], name, review_values.C_RULES[name]])
        unit.lines = raw.decode('utf-8-sig').split('\n')
        units.append((unit, offset))
        offset += len(unit.functions)
    roots = report['project'].get('roots', [])
    if roots == ['.'] and any(path.startswith('src/') for path in selected):
        roots = ['src']
    exports = review_bindings.exports(units, selected, roots)
    facts = {
        'frameworks': [],
        'control': [],
        'entries': [],
        'classes': [],
        'values': [],
        'guards': [],
        'extra': [],
        'imports': [],
    }
    for unit, start in units:
        _link(functions, events, start, unit, exports)
        facts['entries'].extend(unit.entries)
        for key in ('frameworks', 'control', 'classes', 'values', 'guards', 'extra'):
            facts[key].extend([unit.path, *row] for row in getattr(unit, key))
        facts['imports'].extend(
            [unit.path, *row]
            for row in sorted({v for table in unit.imports.values() for v in table.values()},
                              key=lambda item: (item[0], item[1], item[2] or "", item[3]))
        )
        for fn in unit.functions:
            fn['columns'] = [
                1 + len(unit.lines[line - 1].encode()[: span[0]].decode()) if span else None
                for (line, _, _), span in zip(fn['calls'], fn['spans'])
            ]
    from .review_semantics import enrich

    enrich(units, functions, events, facts, roots, contracts)
    packaging=[]
    del units
    for event in events:
        event['id'] = event_id(release['commit'], event)
    for i, fn in enumerate(functions):
        names.add(fn['name'].split('.')[-1])
        if 'body' in fn:
            groups[fn.pop('body')].append(i)
    for path, blob, raw, reason in inventory_git.selected_files(root, release['commit'], (), _extra):
        if path.rsplit('/', 1)[-1] in MANIFESTS:
            if not reason and path.rsplit('/',1)[-1] in ('pyproject.toml','setup.py','setup.cfg'):
                packaging.append((path,raw))
            packages = None if reason else review_bindings.dependencies(path, raw)
            manifests.append({'path': path, 'blob': blob, 'skip': reason, 'packages': packages})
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
    review_access.annotate(functions,facts,selected,packaging,exports)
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
        'facts': facts,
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
