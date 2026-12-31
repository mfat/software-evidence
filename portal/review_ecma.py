"""Static Node core API inventory and local ESM/CommonJS entry points."""

import re
from collections import Counter

FACTS = {}
API = {}
for category, modules in {
    'file-read': {
        'fs': 'readFile readFileSync createReadStream readdir readdirSync stat statSync existsSync read readSync realpath realpathSync lstat lstatSync readlink readlinkSync access accessSync'
    },
    'file-write': {
        'fs': 'writeFile writeFileSync appendFile appendFileSync createWriteStream unlink unlinkSync mkdir mkdirSync rename renameSync write writeSync chmod chmodSync chown chownSync fsync fsyncSync rm rmSync'
    },
    'file-open': {'fs': 'open openSync close closeSync'},
    'network': {
        'http': 'get request createServer',
        'https': 'get request createServer',
        'net': 'connect createConnection createServer',
    },
    'process': {'child_process': 'exec execSync execFile execFileSync spawn spawnSync fork'},
}.items():
    for mod, members in modules.items():
        for member in members.split():
            API[f'{mod}.{member}'] = (category, 'node.' + category)
            if mod == 'fs' and member in [
                'readFile',
                'readdir',
                'stat',
                'lstat',
                'realpath',
                'readlink',
                'access',
                'writeFile',
                'appendFile',
                'unlink',
                'mkdir',
                'rename',
                'chmod',
                'chown',
                'rm',
                'open',
            ]:
                API['fs.promises.' + member] = API['fs.' + member]
RULES = {rule: category for category, rule in API.values()}
IDENT = r'[a-zA-Z_$][a-zA-Z0-9_$]*'


def facts(source, rows):
    return {}


def valid(name):
    return bool(re.fullmatch(IDENT + r'(?:\.' + IDENT + r')*', name))


def field(n, key):
    return n.child_by_field_name(key)


def value(n):
    if n and n.end_byte - n.start_byte <= 256:
        return n.text.decode()
    return ''


def nodes(root):
    stack = [root]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.named_children))


def scan(path, source, unit=None):
    from tree_sitter import Language, Parser

    if path.endswith(('.ts', '.tsx', '.mts', '.cts')):
        import tree_sitter_typescript as ts

        grammar = ts.language_tsx() if path.endswith('.tsx') else ts.language_typescript()
    else:
        import tree_sitter_javascript as js

        grammar = js.language()
    root = Parser(Language(grammar)).parse(source.encode()).root_node
    typed = {}
    if path.endswith(('.ts', '.tsx', '.mts', '.cts')):
        from .review_typescript import inspect

        info = inspect(source, '.' + path.rsplit('.', 1)[-1])
        if info and info['clean']:
            typed = {
                (line, col): (name, kind) for line, col, name, kind in info['calls'] if name in API
            }
        elif root.has_error:
            raise SyntaxError()
        if unit:
            unit.compiler = (
                'syntax confirmed'
                if info and info['clean']
                else 'compiler unavailable'
                if info is None
                else 'compiler syntax disagreement'
            )
    if root.has_error:
        # Keep the original offsets. Accept only inserted punctuation on a
        # syntactically valid compiler input, never a skipped ERROR subtree.
        stack = [root]
        repairs = []
        while stack:
            part = stack.pop()
            if part.is_error or (part.is_missing and part.type not in (',', ';')):
                raise SyntaxError()
            if part.is_missing:
                repairs.append(part.start_point.row + 1)
            stack.extend(x for x in part.children if x.has_error)
        if not repairs or not path.endswith(('.ts', '.tsx', '.mts', '.cts')):
            raise SyntaxError()
        if unit:
            unit.repairs = sorted(set(repairs))
    aliases = {}
    exports = set()
    bindings = Counter()

    def module(n):
        name = value(n)[1:-1].removeprefix('node:').replace('fs/promises', 'fs.promises')
        return (
            name
            if name in ('util', 'fs', 'fs.promises', 'http', 'https', 'net', 'child_process')
            else ''
        )

    def required(n):
        if not n:
            return ''
        if n.type == 'member_expression':
            obj = field(n, 'object')
            if obj.type == 'call_expression':
                base = required(obj)
                if base:
                    return base + '.' + value(field(n, 'property'))
        if n.type == 'call_expression' and value(field(n, 'function')) == 'require':
            args = field(n, 'arguments').named_children
            if len(args) == 1 and args[0].type == 'string':
                return module(args[0])
        return ''

    def canonical_name(n):
        root, sep, rest = value(n).partition('.')
        if root in aliases and root not in blocked and not bindings[value(n)] > 1:
            return aliases[root] + sep + rest
        return ''

    def wrapped(n):
        if not n or n.type != 'call_expression':
            return ''
        args = field(n, 'arguments').named_children
        if len(args) != 1 or canonical_name(field(n, 'function')) != 'util.promisify':
            return ''
        target = canonical_name(args[0])
        if target in API and not target.endswith('Sync') and not target.startswith('fs.promises.'):
            return target
        return ''

    def bind(n, mod):
        if not n:
            return
        if n.type in ('identifier', 'shorthand_property_identifier_pattern'):
            key = value(n)
            bindings[key] += 1
            if mod:
                aliases[key] = mod
        elif n.type == 'object_pattern':
            for item in n.named_children:
                member = field(item, 'key') or item
                bind(field(item, 'value') or item, mod + '.' + value(member) if mod else '')

    funcs = (
        'function_declaration',
        'function_expression',
        'arrow_function',
        'method_definition',
        'generator_function_declaration',
        'generator_function',
    )
    for n in nodes(root):
        if n.type == 'import_statement':
            mod = module(field(n, 'source'))
            for item in nodes(n):
                if item.type == 'import_specifier':
                    key = field(item, 'name')
                    bind(field(item, 'alias') or key, mod + '.' + value(key) if mod else '')
                if item.type == 'identifier' and item.parent.type in (
                    'namespace_import',
                    'import_clause',
                ):
                    bind(item, mod)
        elif n.type == 'catch_clause':
            bind(field(n, 'parameter'), '')
        elif n.type == 'variable_declarator':
            arg = field(n, 'value')
            bind(
                field(n, 'name'),
                required(arg) if n.parent.parent.type in ('program', 'export_statement') else '',
            )
        elif n.type in ('assignment_expression', 'augmented_assignment_expression'):
            left = value(field(n, 'left'))
            bindings[left] += 1
            if re.fullmatch(r'(?:module\.)?exports(?:\.' + IDENT + ')?', left):
                right = field(n, 'right')
                if right.type == 'identifier':
                    exports.add(value(right))
                if right.type == 'object':
                    for child in right.named_children:
                        exports.add(value(field(child, 'value') or child))
        elif n.type == 'export_specifier' and not field(n.parent.parent, 'source'):
            exports.add(value(field(n, 'name')))
        elif n.type == 'export_statement' and field(n, 'value'):
            exports.add(value(field(n, 'value')))
        elif n.type in funcs:
            if n.type.endswith('declaration'):
                bind(field(n, 'name'), '')
            params = field(n, 'parameters') or field(n, 'parameter')
            if params:
                for x in nodes(params):
                    if x.type in ('identifier', 'shorthand_property_identifier_pattern'):
                        bindings[value(x)] += 1
    blocked = {k for k, v in bindings.items() if v > 1}
    if bindings['require']:
        aliases.clear()
    accessors = set()
    for node in nodes(root):
        if (
            node.type == 'variable_declarator'
            and node.parent.type == 'lexical_declaration'
            and node.parent.parent.type in ('program', 'export_statement')
            and node.parent.children[0].type == 'const'
        ):
            name = value(field(node, 'name'))
            api = wrapped(field(node, 'value'))
            if api and bindings[name] == 1 and valid(name):
                aliases[name] = api
        if node.type == 'method_definition' and node.parent.parent.type in (
            'class_declaration',
            'class',
        ):
            for child in node.children:
                if child.type in ('get', 'set'):
                    cls = value(field(node.parent.parent, 'name')) or 'DefaultClass'
                    accessors.add((cls, value(field(node, 'name')), child.type))
    rows = []
    lines = source.split('\n')

    def visit(n, fn=None, cls='', public=False):
        line, col = n.start_point
        if n.type == 'export_statement':
            public = True
        if n.type in ('class_declaration', 'abstract_class_declaration', 'class'):
            cls = value(field(n, 'name')) or 'DefaultClass'
            public = public or cls in exports
        if n.type in funcs:
            key = value(field(n, 'name'))
            if n.parent.type == 'variable_declarator':
                key = value(field(n.parent, 'name'))
            if n.parent.type == 'assignment_expression':
                lhs = value(field(n.parent, 'left'))
                if re.fullmatch(r'(?:module\.)?exports(?:\.' + IDENT + ')?', lhs):
                    public = True
                    key = lhs.split('.')[-1]
            if key.startswith('#') and valid(key[1:]):
                key = '_private_' + key[1:]
            if not valid(key):
                key = f'callback_{line + 1}_{col}'
            if n.type == 'method_definition':
                public = (
                    public
                    and not any(value(c) in ('private', 'protected') for c in n.children)
                    and not value(field(n, 'name')).startswith('#')
                )
                key = (cls or 'object') + '.' + key
            elif fn:
                key = fn['name'] + '.' + key
            else:
                public = public or key in exports
            fn = {
                'path': path,
                'offset': n.start_byte,
                'name': key,
                'line': line + 1,
                'end': n.end_point.row + 1,
                'calls': [],
                'spans': [],
            }
            if n.type == 'method_definition':
                for child in n.children:
                    if child.type in ('get', 'set'):
                        fn['accessor'] = child.type
            if unit:
                unit.functions.append(fn)
                unit.shadowed[id(fn)] = blocked
                if public and valid(key):
                    if 'accessor' in fn:
                        unit.roots.append(('module API', (key, len(unit.functions) - 1), line + 1))
                    else:
                        unit.roots.append(('module API', key, line + 1))
            public = False
        if (
            unit
            and fn
            and n.type == 'member_expression'
            and cls
            and fn['name'].startswith(cls + '.')
            and fn['name'].count('.') == 1
            and value(field(n, 'object')) == 'this'
        ):
            prop = value(field(n, 'property'))
            parent = n.parent
            left = field(parent, 'left') == n
            modes = ['get']
            if parent.type == 'assignment_expression' and left:
                modes = ['set']
            elif parent.type == 'update_expression' or (
                parent.type == 'augmented_assignment_expression' and left
            ):
                modes = ['get', 'set']
            elif parent.type == 'unary_expression' and parent.children[0].type == 'delete':
                modes = []
            for mode in modes:
                if (cls, prop, mode) in accessors and valid(prop):
                    fn['calls'].append([line + 1, 'this.' + mode + ':' + prop, None])
                    fn['spans'].append([col, n.end_point.row + 1, n.end_point.column])
        if n.type == 'call_expression':
            spelling = value(field(n, 'function'))
            if spelling.startswith('this.#'):
                spelling = 'this._private_' + spelling[6:]
            callee = field(n, 'function')
            canonical = typed.get((line, col), (None,))[0] or wrapped(callee) or canonical_name(callee)
            if unit and (line, col) in typed:
                if not hasattr(unit, 'signature_sites'):
                    unit.signature_sites = []
                unit.signature_sites.append([line + 1, col, canonical, typed[line, col][1]])
            if canonical in API:
                category, rule = API[canonical]
                rows.append(
                    {
                        'line': line + 1,
                        'end': n.end_point.row + 1,
                        'column': 1 + len(lines[line].encode()[:col].decode()),
                        'symbol': canonical,
                        'function': fn['name'] if fn else '<module>',
                        'category': category,
                        'rule': rule,
                    }
                )
            if unit:
                if fn:
                    symbol = (
                        canonical if canonical in API else spelling if valid(spelling) else 'dynamic'
                    )
                    if symbol.startswith('this.') and cls and fn['name'].startswith(cls + '.'):
                        symbol = 'self.' + symbol[5:]
                    fn['calls'].append([line + 1, symbol, None])
                    fn['spans'].append([col, n.end_point.row + 1, n.end_point.column])
                args = field(n, 'arguments').named_children
                if args and (
                    canonical in ('http.createServer', 'https.createServer', 'net.createServer')
                    or spelling in ('setTimeout', 'setInterval', 'setImmediate', 'queueMicrotask')
                    and not bindings[spelling]
                ):
                    cb = args[-1] if canonical.endswith('.createServer') else args[0]
                    name = value(field(cb, 'name')) or (
                        value(cb)
                        if cb.type == 'identifier'
                        else f'callback_{cb.start_point.row + 1}_{cb.start_point.column}'
                    )
                    if cb.type in funcs and fn:
                        name = fn['name'] + '.' + name
                    if cb.type in funcs or cb.type == 'identifier' and bindings[name] == 1:
                        unit.roots.append(('event callback', name, line + 1))
        for child in n.named_children:
            if n.type == 'call_expression' and child == field(n, 'function') and wrapped(child):
                continue
            visit(child, fn, cls, public)

    visit(root)
    return rows
