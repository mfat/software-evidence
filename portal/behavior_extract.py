"""Select a closed Python function without importing the application.

Selection only inspects syntax. Loading is for the isolated worker, after the
caller has verified the release blob. The syntax filter is not a process sandbox.
"""
import ast
from collections import Counter
from dataclasses import dataclass
import ipaddress
import re
from types import SimpleNamespace
from urllib.parse import urlparse, urlsplit
import warnings


_CONTRACTS = {'paired-examples', 'redact-text', 'web-address', 'loopback-url', 'public-url-error', 'connection-ready'}
_TYPES = {'str': str, 'bool': bool, 'int': int}
_BUILTINS = dict(_TYPES, ValueError=ValueError, OSError=OSError)
_URLS = {'urlsplit': urlsplit, 'urlparse': urlparse}
_METHODS = {'strip': (0,1), 'rstrip': (0,1), 'lower': (0,), 'casefold': (0,),
            'startswith': (1,), 'endswith': (1,), 'replace': (2,)}
_FIELDS = {'hostname','scheme','username','password','is_loopback'}


def _need(condition):
    if not condition:
        # Do not include source text, names supplied by the application or arguments.
        raise ValueError('Unsupported or ambiguous Python function')


def _bindings(tree):
    """Count direct and conditional bindings, including deletions and import aliases."""
    counts = Counter()
    stack = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            counts[node.name] += 1
            # Defaults, annotations and decorators are evaluated in the outer scope.
            stack.extend(child for child in ast.iter_child_nodes(node) if not isinstance(child,ast.stmt))
            continue
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            for alias in node.names:
                _need(alias.name!='*')
                counts[alias.asname or alias.name.partition('.')[0]] += 1
        if isinstance(node,ast.Name) and isinstance(node.ctx,(ast.Store,ast.Del)):
            counts[node.id] += 1
        if isinstance(node,ast.Attribute) and isinstance(node.ctx,(ast.Store,ast.Del)):
            owner = node.value
            while isinstance(owner,ast.Attribute):
                owner = owner.value
            if isinstance(owner,ast.Name):
                counts[owner.id] += 1
        if isinstance(node,(ast.ExceptHandler,ast.MatchAs,ast.MatchStar)) and node.name:
            counts[node.name] += 1
        if isinstance(node,ast.MatchMapping) and node.rest:
            counts[node.rest] += 1
        stack.extend(ast.iter_child_nodes(node))
    for node in ast.walk(tree):
        if isinstance(node,ast.Global):
            counts.update(node.names)
    return counts


def _literal(node):
    return isinstance(node,ast.Constant) and type(node.value) is str and len(node.value)<=2048


def _namespace(tree, fn, required, patterns, counts=None):
    """Resolve only unaliased standard library imports and direct re.compile literals."""
    if counts is None:
        counts = _bindings(tree)
    _need(fn.name not in required and counts[fn.name]==1)
    for key in required:
        _need(counts[key]==(0 if key in _BUILTINS else 1))
    resolved = set(_BUILTINS)
    regexes = {}
    for node in tree.body:
        if isinstance(node,ast.Import):
            resolved.update(a.name for a in node.names if not a.asname and
                            a.name in ('re','socket','ipaddress'))
        if isinstance(node,ast.ImportFrom) and not node.level and node.module=='urllib.parse':
            resolved.update(a.name for a in node.names if not a.asname and a.name in _URLS)
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            name=node.targets[0].id
            if name in patterns:
                call=node.value
                _need(isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                      and isinstance(call.func.value,ast.Name) and call.func.value.id=='re'
                      and call.func.attr=='compile' and len(call.args)==1 and not call.keywords
                      and _literal(call.args[0]))
                regexes[name]=call.args[0].value
    _need(regexes.keys()==patterns and required <= resolved | patterns)
    return regexes


class _Check(ast.NodeVisitor):
    """The accepted subset has no loops, arbitrary imports, indirect calls or object mutation."""
    def __init__(self,fn,contract):
        args=fn.args
        params=args.posonlyargs+args.args
        ready=contract=='connection-ready'
        _need(not fn.decorator_list and not getattr(fn,'type_params',()) and
              not args.kwonlyargs and not args.vararg and not args.kwarg and
              len(params)==(2 if ready else 1) and len(set(p.arg for p in params))==len(params))
        _need(not args.defaults or (ready and len(args.defaults)==1 and
              isinstance(args.defaults[0],ast.Constant) and args.defaults[0].value is None))
        if contract=='paired-examples':
            _need(params[0].annotation is None or (isinstance(params[0].annotation,ast.Name)
                  and params[0].annotation.id=='str'))
            _need(fn.returns is None or (isinstance(fn.returns,ast.Name) and fn.returns.id in ('str','bool')))
        self.connector = params[1].arg if ready else None
        self.required=set()
        self.patterns=set()
        self.locals={p.arg for p in params}
        self.contract=contract
        self.injections=0
        for annotation in [fn.returns,*(p.annotation for p in params)]:
            if annotation is not None:
                _need(isinstance(annotation,ast.Name) and annotation.id in _TYPES)
                self.required.add(annotation.id)
        body=fn.body
        if isinstance(body[0],ast.Expr) and _literal(body[0].value):
            body=body[1:]
        _need(body and any(isinstance(n,ast.Return) for n in ast.walk(fn)))
        for stmt in body:
            self.visit(stmt)
        _need(not self.locals.intersection(self.required) and self.injections==int(ready))
        _need(len(self.patterns)<=12 and not self.patterns.intersection(
            set(_BUILTINS) | set(_URLS) | {'re','socket','ipaddress'}))

    def generic_visit(self,node):
        _need(isinstance(node,(ast.If,ast.Return,ast.BoolOp,ast.And,ast.Or,ast.UnaryOp,ast.Not,
                              ast.Compare,ast.Eq,ast.NotEq,ast.In,ast.NotIn,ast.Is,ast.IsNot,
                              ast.Tuple,ast.Load,ast.IfExp)))
        super().generic_visit(node)

    def visit_Assign(self,node):
        _need(len(node.targets)==1 and isinstance(node.targets[0],ast.Name))
        key=node.targets[0].id
        _need(key!=self.connector)
        self.visit(node.value)
        self.locals.add(key)

    def visit_Name(self,node):
        _need(isinstance(node.ctx,ast.Load) and node.id in self.locals and node.id!=self.connector)

    def visit_Constant(self,node):
        _need(_literal(node) or node.value is None or type(node.value) is bool
              or (type(node.value) is int and node.value.bit_length()<=32))

    def visit_Attribute(self,node):
        allowed=node.attr in _FIELDS or (self.contract=='paired-examples' and node.attr=='path')
        _need(allowed and isinstance(node.ctx,ast.Load))
        self.visit(node.value)

    def visit_Call(self,node):
        fn,args=node.func,node.args
        _need(not node.keywords)
        if isinstance(fn,ast.Name):
            _need(fn.id in ('str','urlparse','urlsplit') and len(args)==1)
            self.required.add(fn.id)
        else:
            _need(isinstance(fn,ast.Attribute))
            if fn.attr=='sub':
                _need(self.contract=='redact-text' and isinstance(fn.value,ast.Name)
                      and len(args)==2 and _literal(args[0]))
                self.patterns.add(fn.value.id)
                self.required.update(('re',fn.value.id))
            elif fn.attr=='ip_address':
                _need(isinstance(fn.value,ast.Name) and fn.value.id=='ipaddress' and len(args)==1)
                self.required.add('ipaddress')
            else:
                _need(len(args) in _METHODS.get(fn.attr,()))
                self.visit(fn.value)
        for arg in args:
            self.visit(arg)

    def visit_Try(self,node):
        _need(not node.finalbody and not node.orelse and len(node.handlers)==1)
        handler=node.handlers[0]
        _need(not handler.name and isinstance(handler.type,ast.Name)
              and handler.type.id in ('ValueError','OSError'))
        self.required.add(handler.type.id)
        for stmt in node.body+handler.body:
            self.visit(stmt)

    def visit_With(self,node):
        # The connector parameter cannot be read or invoked in any other position.
        _need(self.connector and len(node.items)==1 and not node.items[0].optional_vars)
        call=node.items[0].context_expr
        _need(isinstance(call,ast.Call) and len(call.args)==1 and len(call.keywords)==1
              and call.keywords[0].arg=='timeout')
        fn=call.func
        if isinstance(fn,ast.BoolOp):
            _need(isinstance(fn.op,ast.Or) and len(fn.values)==2)
            fn,other=fn.values
            _need(isinstance(other,ast.Attribute) and other.attr=='create_connection'
                  and isinstance(other.value,ast.Name) and other.value.id=='socket')
            self.required.add('socket')
        _need(isinstance(fn,ast.Name) and fn.id==self.connector)
        self.injections+=1
        self.visit(call.args[0])
        self.visit(call.keywords[0].value)
        for stmt in node.body:
            self.visit(stmt)


@dataclass(frozen=True)
class _Substitution:
    """Keep Python's replacement-template parsing in a trusted library frame.

    CPython resolves re helpers through the calling frame for backreferences.
    A selected function must never receive an import built-in for this.
    """
    pattern: re.Pattern

    def sub(self,replacement,text):
        return self.pattern.sub(replacement,text)


@dataclass(frozen=True)
class _Selection:
    _function: ast.FunctionDef
    _names: tuple
    _regexes: dict

    @property
    def line(self):
        return self._function.lineno

    @property
    def end(self):
        return self._function.end_lineno

    @property
    def dependencies(self):
        return list(self._names)

    def load(self):
        """Worker only. No application imports or top-level statements are compiled."""
        available = dict(_BUILTINS,**_URLS,ipaddress=SimpleNamespace(ip_address=ipaddress.ip_address),
                         socket=SimpleNamespace(create_connection=None))
        env={name:available[name] for name in self._names if name in available}
        env.update({key:_Substitution(re.compile(pattern)) for key,pattern in self._regexes.items()})
        env['__builtins__']={}
        code=compile(ast.Module(body=[self._function],type_ignores=[]),'<selected>','exec',
                     dont_inherit=True,optimize=0)
        exec(code,env)
        return env[self._function.name]


def _inspect(tree,fn,contract,counts=None):
    _need(fn.name.isascii() and fn.name.isidentifier() and contract in _CONTRACTS)
    _need(fn.end_lineno-fn.lineno<80 and sum(1 for _ in ast.walk(fn))<=350)
    check=_Check(fn,contract)
    patterns=_namespace(tree,fn,check.required,check.patterns,counts)
    return _Selection(fn,tuple(sorted(check.required)),patterns)


def candidate_names(tree,contract):
    """A cheap first pass for discovery. Recheck each shortlisted function against its bytes."""
    counts=_bindings(tree)
    for fn in tree.body:
        if isinstance(fn,ast.FunctionDef):
            try:
                _inspect(tree,fn,contract,counts)
            except (RecursionError,OverflowError,ValueError):
                continue
            yield fn.name


def select(source:bytes,name:str,contract:str):
    """Inspect a pinned UTF-8 file without executing the file or compiling its regexes."""
    _need(type(source) is bytes and 0<len(source)<=1024*1024 and type(name) is str
          and name.isascii() and name.isidentifier() and type(contract) is str
          and contract in _CONTRACTS and b'\r' not in source.replace(b'\r\n',b''))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            tree=ast.parse(source.decode('utf-8-sig'),filename='<source>')
        found=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name==name]
        _need(len(found)==1)
        return _inspect(tree,found[0],contract)
    except (SyntaxError,UnicodeError,RecursionError,OverflowError,ValueError):
        raise ValueError('Unsupported or ambiguous Python function') from None
