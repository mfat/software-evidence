"""Bounded, source-only tracing for a single Python parameter and call slot.

The only inputs are a map of relative paths to bytes and a location query.
No imports, reflection, bytecode generation, filesystem access or target execution.
"""
import ast
from dataclasses import dataclass
import warnings

from .core import require


ENDPOINTS = {'open', 'logging.info', 'os.replace', 'urllib.parse.urlsplit'}


class _Stop(Exception):
    def __init__(self, reason, point):
        self.reason = reason
        self.point = point


@dataclass(frozen=True)
class _Value:
    """A copy keeps the earlier binding even after its old name is reassigned."""
    path: tuple = ()
    reason: str | None = None
    boundary: list | None = None

    def step(self, kind, point):
        if not self.path:
            return self
        return _Value((*self.path, [kind, *point]))


def _parameters(fn):
    return fn.args.posonlyargs + fn.args.args


def _name(expr):
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        base = _name(expr.value)
        return base + '.' + expr.attr if base else ''
    return ''


class _Module:
    def __init__(self, file, raw):
        self.file = file
        self.bindings = {}
        self.imports = []
        self.imported_modules = {}
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                text = raw.decode('utf-8-sig').replace('\r\n', '\n')
                require('\r' not in text, 'Unsupported source line endings')
                self.lines = text.split('\n')
                self.tree = ast.parse(text)
                self.body = self.tree.body
        except (SyntaxError, UnicodeError, RecursionError, ValueError):
            raise ValueError('Unreadable Python module') from None

    def point(self, node):
        line = self.lines[node.lineno - 1].encode()
        start = node.col_offset
        end = node.end_col_offset if node.end_lineno == node.lineno else len(line)
        return [self.file, node.lineno, len(line[:start].decode()) + 1, line[start:end].decode()]

    def bind(self, name, target):
        require(name not in self.bindings, 'Ambiguous module binding')
        self.bindings[name] = target

    def index(self, files):
        # Imported symbol names are relative to this isolated tree, never sys.path.
        require(self.file[:-3] + '/__init__.py' not in files, 'Ambiguous Python module')
        package = self.file.split('/')[:-1]
        for i in range(1, len(package) + 1):
            init = '/'.join(package[:i]) + '/__init__.py'
            require(init in files, 'Missing package initializer')
            require('/'.join(package[:i]) + '.py' not in files, 'Ambiguous package')
            # Only explicit submodule bindings are resolved. Initializer code
            # is a dependency, never a source of re-exported functions.
            _Module(init, files[init])
        for stmt in self.body:
            if isinstance(stmt, ast.FunctionDef):
                self.bind(stmt.name, stmt)
            elif isinstance(stmt, ast.ClassDef):
                self.bind(stmt.name, None)
            elif isinstance(stmt, ast.Assign) and all(isinstance(t, ast.Name) for t in stmt.targets):
                require(not any(isinstance(n, ast.NamedExpr) for n in ast.walk(stmt.value)),
                        'Unsupported module-level assignment')
                for target in stmt.targets:
                    self.bind(target.id, None)
            elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
                prefix = []
                if isinstance(stmt, ast.ImportFrom):
                    if stmt.level:
                        require(stmt.level <= len(package), 'Import outside package')
                        prefix = package[:len(package) + 1 - stmt.level]
                    if stmt.module:
                        prefix += stmt.module.split('.')
                for alias in stmt.names:
                    require(alias.name != '*', 'Wildcard imports are unsupported')
                    name = alias.asname or alias.name.split('.')[0]
                    target = '.'.join([*prefix, alias.name])
                    # 'import pkg.a' binds pkg, but it doesn't load pkg.b. An
                    # imported function cannot supply arbitrary attributes either.
                    if isinstance(stmt, ast.Import) or target.replace('.', '/') + '.py' in files:
                        visible = alias.asname or alias.name
                        owner = ('module', name if '.' in visible else target)
                        if name not in self.bindings:
                            self.bind(name, owner)
                        require(self.bindings[name] == owner and visible not in self.imported_modules,
                                'Ambiguous imported module name')
                        self.imported_modules[visible] = target
                    else:
                        self.bind(name, target)
                self.imports.append(self.point(stmt))
            elif not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)):
                raise ValueError('Unsupported module-level binding')


def _location(value, files):
    require(type(value) is list and len(value) == 4 and isinstance(value[0], str)
            and value[0] in files and all(type(n) is int and n > 0 for n in value[1:3])
            and isinstance(value[3], str) and value[3], 'Invalid or missing source location')


class _Scan:
    def __init__(self, files, query):
        require(type(query) is dict and set(query) == {'source', 'use', 'argument'}
                and type(query['argument']) is int and query['argument'] >= 0, 'Invalid path question')
        self.files = files
        self.modules = {}
        self.slot = query['argument']
        self.source, self.use = query['source'], query['use']
        _location(self.source, files)
        _location(self.use, files)
        self.entry = self.module(self.source[0])
        self.target = self.module(self.use[0])
        starts = [(fn, arg) for fn in self.entry.body if isinstance(fn, ast.FunctionDef)
                  for arg in _parameters(fn) if self.entry.point(arg) == self.source]
        require(len(starts) == 1, 'Parameter citation did not match')
        self.start, self.input = starts[0]
        selected = [call for call in ast.walk(self.target.tree)
                    if isinstance(call, ast.Call) and self.target.point(call.func) == self.use]
        require(len(selected) == 1 and self.slot < len(selected[0].args), 'Call or argument citation did not match')
        self.end = selected[0]
        self.observed = None
        self.operation = None
        self.receivers = set()
        self.active = set()
        self.remaining = 4096

    def module(self, file):
        require(file in self.files, 'Missing Python module')
        if file not in self.modules:
            module = _Module(file, self.files[file])
            module.index(self.files)
            self.modules[file] = module
        return self.modules[file]

    def walk(self):
        values = [_Value((['parameter', *self.source],)) if p is self.input
                  else _Value((), 'other_parameter', self.entry.point(p)) for p in _parameters(self.start)]
        try:
            self.function(self.entry, self.start, values)
            if self.observed is None:
                raise _Stop('no_modeled_call', self.use)
        except _Stop as stop:
            return dict(result='unresolved', imports=self.entry.imports, path=[],
                        reason=stop.reason, boundary=stop.point)
        value = self.observed
        return dict(result='reaches' if value.path else 'does_not_reach',
                    imports=self.entry.imports, path=list(value.path),
                    reason=value.reason, boundary=value.boundary)

    def function(self, module, fn, args):
        if fn in self.active or len(self.active) >= 32:
            raise _Stop('recursive_or_deep_call', module.point(fn))
        self.active.add(fn)
        try:
            return _Frame(self, module, fn, args).visit()
        finally:
            self.active.remove(fn)


class _Frame:
    """Visit statements in order with a fresh parameter environment for each call."""
    def __init__(self, scan, module, fn, args):
        self.scan, self.module, self.fn = scan, module, fn
        self.point = module.point
        params = _parameters(fn)
        spec = fn.args
        if (fn.decorator_list or spec.vararg or spec.kwarg or spec.kwonlyargs or spec.defaults
                or len(params) != len(args) or len({p.arg for p in params}) != len(params)):
            raise _Stop('unsupported_signature', self.point(fn))
        self.values = dict(zip((p.arg for p in params), args, strict=True))
        # Python binds locals throughout the entire function, even before a store.
        self.locals = set()
        for stmt in fn.body:
            for node in ast.walk(stmt):
                if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    self.locals.add(node.id)
                if isinstance(node, (ast.Yield, ast.YieldFrom, ast.Import, ast.ImportFrom, ast.Global,
                                     ast.Nonlocal, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    raise _Stop('unsupported_scope', self.point(node))

    def _guard(self, stmt):
        # A conditional side operation can prevent execution but cannot change
        # the lexical operand. Reject writes, exits, unknown calls and handlers
        # that bind a name. Never skip the selected operation itself.
        for node in ast.walk(stmt):
            if isinstance(node, ast.stmt) and not isinstance(node, (ast.If, ast.Expr, ast.Try, ast.Pass)):
                return False
            if isinstance(node, ast.ExceptHandler) and node.name:
                return False
            if isinstance(node, (ast.NamedExpr, ast.comprehension, ast.Lambda, ast.Await)):
                return False
            if isinstance(node, ast.Call):
                name = _name(node.func)
                if (name not in ('os.path.exists', 'os.chmod') or node is self.scan.end
                        or self.module.imported_modules.get('os') != 'os'
                        or 'os' in self.locals or 'os' in self.values
                        or 'os.py' in self.scan.files or 'os/__init__.py' in self.scan.files):
                    return False
        return True

    def _guarded_return(self, stmt):
        # A failing call may produce a different return value. Only inspect
        # the argument *inside* the attempt and never propagate its result.
        if (stmt.orelse or stmt.finalbody or len(stmt.body) != 1
                or not isinstance(stmt.body[0], ast.Return)
                or not isinstance(stmt.body[0].value, ast.Call)
                or any(h.name or not isinstance(h.type, ast.Name) or len(h.body) != 1
                       or not isinstance(h.body[0], ast.Return)
                       or not isinstance(h.body[0].value, ast.Constant) for h in stmt.handlers)):
            raise _Stop('exception_path', self.point(stmt))
        self.call(stmt.body[0].value)
        if self.scan.observed is None:
            raise _Stop('exception_path', self.point(stmt))

    def visit(self):
        for stmt in self.fn.body:
            self.scan.remaining -= 1
            if self.scan.remaining < 0:
                raise _Stop('step_limit', self.point(stmt))
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                name = stmt.targets[0]
                value = self.expression(stmt.value)
                previous = self.values.get(name.id)
                if previous and previous.path and value and not value.path:
                    value = _Value((), 'reassigned', self.point(stmt))
                self.values[name.id] = value.step('assign', self.point(name)) if value else None
            elif isinstance(stmt, ast.Return):
                if stmt.value is None:
                    return None
                value = self.expression(stmt.value)
                if isinstance(stmt.value, ast.Constant):
                    return _Value((), 'constant_return', self.point(stmt))
                return value.step('return', self.point(stmt)) if value else None
            elif isinstance(stmt, ast.Expr):
                self.expression(stmt.value)
            elif isinstance(stmt, ast.Try):
                return self._guarded_return(stmt)
            elif isinstance(stmt, ast.If):
                if not self._guard(stmt):
                    raise _Stop('conditional', self.point(stmt))
            elif not isinstance(stmt, ast.Pass):
                raise _Stop('unsupported_statement', self.point(stmt))
        return None

    def expression(self, node):
        if isinstance(node, ast.Name):
            value = self.values.get(node.id)
            if value is None:
                raise _Stop('unknown_binding', self.point(node))
            return value
        if isinstance(node, ast.Constant):
            return _Value((), 'literal', self.point(node))
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.Tuple):
            # The members can be read, but the tuple itself isn't a scalar copy.
            for element in node.elts:
                self.expression(element)
            return None
        if isinstance(node, ast.Subscript):
            raise _Stop('dynamic_index', self.point(node))
        raise _Stop('unsupported_expression', self.point(node))

    def call(self, call):
        if call.keywords or any(isinstance(a, ast.Starred) for a in call.args):
            raise _Stop('unsupported_arguments', self.point(call))
        name = _name(call.func)
        if not name:
            # The selected call may be the receiver of later operations.
            # Follow only the leading expression and stop at its input.
            receiver = call.func
            while isinstance(receiver, (ast.Attribute, ast.Call)):
                if receiver is self.scan.end:
                    self.call(receiver)
                    return None
                receiver = receiver.value if isinstance(receiver, ast.Attribute) else receiver.func
            raise _Stop('dynamic_target', self.point(call.func))
        base, dot, _ = name.partition('.')
        if base in self.values or base in self.locals:
            raise _Stop('callback' if not dot else 'dynamic_target', self.point(call))
        binding = self.module.bindings.get(base)
        if dot:
            alias, _, member = name.rpartition('.')
            imported = self.module.imported_modules.get(alias)
            symbol = imported + '.' + member if imported else None
        else:
            symbol = binding if isinstance(binding, str) else None
        if name == 'open' and base not in self.module.bindings:
            symbol = 'open'
        package = (symbol or '').partition('.')[0]
        external = symbol == 'open' or not {package + '.py', package + '/__init__.py'} & self.scan.files.keys()
        args = [self.expression(a) for a in call.args]
        if any(v is None for v in args):
            raise _Stop('unknown_value', self.point(call))
        if symbol in ENDPOINTS and external:
            if call is self.scan.end:
                if self.scan.observed is not None:
                    raise _Stop('multiple_visits', self.point(call))
                self.scan.operation = symbol
                i = self.scan.slot
                self.scan.observed = args[i].step('use', self.point(call.args[i]))
            return None
        if call is self.scan.end:
            raise _Stop('unsupported_endpoint', self.point(call.func))
        if isinstance(binding, ast.FunctionDef) and not dot:
            module, fn = self.module, binding
        elif symbol and '.' in symbol:
            path, _, function = symbol.rpartition('.')
            file = path.replace('.', '/') + '.py'
            if file not in self.scan.files:
                raise _Stop('unknown_target', self.point(call))
            module = self.scan.module(file)
            fn = module.bindings.get(function)
            if not isinstance(fn, ast.FunctionDef):
                raise _Stop('unknown_target', self.point(call))
        else:
            raise _Stop('unknown_target', self.point(call))
        params = _parameters(fn)
        if len(params) != len(args):
            raise _Stop('unsupported_arguments', self.point(call))
        carries = any(v.path for v in args)
        bound = []
        for arg, param, value in zip(call.args, params, args, strict=True):
            if value.path:
                value = value.step('argument', self.point(arg)).step('parameter', module.point(param))
            elif carries:
                value = _Value((), 'different_argument', self.point(call))
            elif value.reason == 'literal' and any(
                    old.name == fn.name and old is not fn for old in self.scan.receivers):
                value = _Value((), 'different_function', self.point(call))
            bound.append(value)
        if carries:
            self.scan.receivers.add(fn)
        return self.scan.function(module, fn, bound)


def analyze(files, query):
    """Reject stale questions. Incomplete analysis cannot produce a negative."""
    require(type(files) is dict and all(
        isinstance(path, str) and path.endswith('.py') and '\\' not in path
        and not set(path.split('/')) & {'', '.', '..'} and isinstance(raw, bytes)
        for path, raw in files.items()), 'Expected relative Python source blobs')
    scan = _Scan(files, query)
    return scan.walk(), scan


def trace(files, query):
    return analyze(files, query)[0]
