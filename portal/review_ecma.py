"""Static Node core API inventory and local ESM/CommonJS entry points."""

import re
from collections import Counter

FACTS = {}
API = {}
for category, modules in {
    'file-read': {
        'fs': 'readFile readFileSync createReadStream readdir readdirSync stat statSync existsSync read readSync'
    },
    'file-write': {
        'fs': 'writeFile writeFileSync appendFile appendFileSync createWriteStream unlink unlinkSync mkdir mkdirSync rename renameSync write writeSync chmod chmodSync chown chownSync fsync fsyncSync rm rmSync'
    },
    'file-open': {'fs': 'open openSync'},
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
            if mod == 'fs' and not member.endswith('Sync'):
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
    if root.has_error:
        raise SyntaxError()
    aliases = {}
    exports = set()
    bindings = Counter()

    def module(n):
        name = value(n)[1:-1].removeprefix('node:').replace('fs/promises', 'fs.promises')
        return name if name in ('fs', 'fs.promises', 'http', 'https', 'net', 'child_process') else ''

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
            mod = ''
            if arg and arg.type == 'call_expression' and value(field(arg, 'function')) == 'require':
                args = field(arg, 'arguments').named_children
                if len(args) == 1 and args[0].type == 'string':
                    mod = module(args[0])
            if n.parent.parent.type not in ('program', 'export_statement'):
                mod = ''
            bind(field(n, 'name'), mod)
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
    rows = []
    lines = source.split('\n')

    def visit(n, fn=None, cls='', public=False):
        line, col = n.start_point
        if n.type == 'export_statement':
            public = True
        if n.type in ('class_declaration', 'class'):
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
            if unit:
                unit.functions.append(fn)
                unit.shadowed[id(fn)] = blocked
                if public and valid(key):
                    unit.roots.append(('module API', key, line + 1))
            public = False
        if n.type == 'call_expression':
            spelling = value(field(n, 'function'))
            if spelling.startswith('this.#'):
                spelling = 'this._private_' + spelling[6:]
            rootname, dot, member = spelling.partition('.')
            canonical = aliases.get(rootname, '') + dot + member if bindings[rootname] == 1 else ''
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
            visit(child, fn, cls, public)

    visit(root)
    return rows
