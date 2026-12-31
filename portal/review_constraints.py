"""Reject specific conditional sites only under consistent direct caller evidence."""

import ast
from collections import defaultdict

from .review_ecma import field, nodes, value


def python_guards(models, scopes, functions):
    actual = {}
    tests = {}
    for i, (_, _, writes, _, calls, _, _) in scopes.items():
        f = functions[i]
        fn = models[f['path']][4][f['name']]
        params = [a.arg for a in fn.args.posonlyargs + fn.args.args]
        if '.' in f['name'] or fn.decorator_list:
            continue
        pos = {}
        for j, ((line, _, target), span) in enumerate(zip(f['calls'], f['spans'])):
            call = calls.get((line, *span))
            if not call:
                continue
            pos[line, span[0]] = j
            if target is not None and not any(isinstance(a, ast.Starred) for a in call.args):
                actual[i, j] = {
                    k: a.value
                    for k, a in enumerate(call.args)
                    if isinstance(a, ast.Constant) and type(a.value) is bool
                }
        changed = {
            n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)
        }
        for stmt in fn.body:
            if not isinstance(stmt, ast.If):
                continue
            cond = stmt.test
            neg = isinstance(cond, ast.UnaryOp) and isinstance(cond.op, ast.Not)
            key = cond.operand if neg else cond
            if (
                not isinstance(key, ast.Name)
                or key.id not in params
                or key.id in changed
                or key.id in writes
            ):
                continue
            for body, excluded in ((stmt.body, neg), (stmt.orelse, not neg)):
                for branch in body:
                    for part in ast.walk(branch):
                        if isinstance(part, ast.Call) and (part.lineno, part.col_offset) in pos:
                            tests[i, pos[part.lineno, part.col_offset]] = (
                                params.index(key.id),
                                excluded,
                                stmt.lineno,
                            )
    return actual, tests


def c_guards(sources, functions, actual, tests):
    try:
        import tree_sitter_c
        from tree_sitter import Language, Parser
    except ImportError:
        return False
    parser = Parser(Language(tree_sitter_c.language()))
    index = defaultdict(dict)
    for i, f in enumerate(functions):
        if f['path'].endswith('.c'):
            index[f['path']][f['line'], f['name']] = i
    for path, ids in index.items():
        root = parser.parse(sources[path].encode()).root_node
        for fn in nodes(root):
            if fn.type != 'function_definition':
                continue
            decl = field(fn, 'declarator')
            while decl and decl.type == 'pointer_declarator':
                decl = field(decl, 'declarator')
            if not decl or decl.type != 'function_declarator':
                continue
            name = field(decl, 'declarator')
            if not name:
                continue
            i = ids.get((name.start_point.row + 1, value(name)))
            if i is None:
                continue
            f = functions[i]
            positions = {
                (line, s[0]): j for j, ((line, _, _), s) in enumerate(zip(f['calls'], f['spans'])) if s
            }
            if not field(decl, 'parameters'):
                continue
            params = []
            for param in field(decl, 'parameters').named_children:
                if param.type != 'parameter_declaration':
                    continue
                ident = field(param, 'declarator')
                while ident and ident.type == 'pointer_declarator':
                    ident = field(ident, 'declarator')
                params.append(value(ident))
            body = field(fn, 'body')
            if not body:
                continue
            for n in nodes(body):
                if n.type == 'call_expression' and not n.has_error:
                    j = positions.get((n.start_point.row + 1, n.start_point.column))
                    if j is not None and f['calls'][j][2] is not None:
                        args = [a for a in field(n, 'arguments').named_children if a.type != 'comment']
                        actual[i, j] = {k: None for k, a in enumerate(args) if value(a) == 'NULL'}
            # Track simple null tests and direct null stores. Other writes invalidate facts.
            state = {p: k for k, p in enumerate(params) if p}

            def guard(stmt, state, positions=positions, i=i):
                add = {}
                if stmt.type == 'if_statement' and not stmt.has_error:
                    cond = field(stmt, 'condition')
                    if not cond or len(cond.named_children) != 1:
                        return add
                    expr = cond.named_children[0]
                    cons = field(stmt, 'consequence')
                    source = value(expr)
                    if source in state and expr.type in ('identifier', 'field_expression'):
                        for n in nodes(cons):
                            if n.type == 'call_expression':
                                j = positions.get((n.start_point.row + 1, n.start_point.column))
                                if j is not None:
                                    tests[i, j] = state[source], None, stmt.start_point.row + 1
                    if (
                        expr.type == 'binary_expression'
                        and value(field(expr, 'operator')) == '=='
                        and value(field(expr, 'right')) == 'NULL'
                    ):
                        source = value(field(expr, 'left'))
                        if (
                            source in state
                            and cons.type == 'compound_statement'
                            and cons.named_children
                        ):
                            last = cons.named_children[-1]
                            if last.type == 'expression_statement' and last.named_children:
                                assign = last.named_children[0]
                                if (
                                    assign.type == 'assignment_expression'
                                    and value(field(assign, 'operator')) == '='
                                    and value(field(assign, 'right')) == 'NULL'
                                    and field(assign, 'left').type == 'field_expression'
                                ):
                                    add[value(field(assign, 'left'))] = state[source]
                return add

            for stmt in body.named_children:
                if not state:
                    break
                add = guard(stmt, state)
                writes = set()
                for n in nodes(stmt):
                    if n.type in ('assignment_expression', 'update_expression'):
                        writes.add(value(field(n, 'left') or field(n, 'argument')))
                # Nested branches and loops can invalidate a field on any iteration.
                for k in list(state):
                    if any(w and (k == w or k.startswith((w + '.', w + '->'))) for w in writes):
                        del state[k]
                if state:
                    for nested in nodes(stmt):
                        if nested != stmt and nested.type == 'if_statement':
                            guard(nested, state)
                state.update(add)
    return True


def analyze(sources, functions, models, scopes, meta):
    actual, tests = python_guards(models, scopes, functions)
    meta['c_guards'] = (
        c_guards(sources, functions, actual, tests) if any(p.endswith('.c') for p in sources) else None
    )
    incoming = defaultdict(lambda: defaultdict(list))
    for i, f in enumerate(functions):
        for j, (_, _, target) in enumerate(f['calls']):
            if target is not None:
                incoming[target][i].append(j)
    rejected = []
    for (owner, site), (slot, excluded, line) in sorted(tests.items()):
        for caller, sites in incoming[owner].items():
            if all(actual.get((caller, j), {}).get(slot, ...) is excluded for j in sites):
                rejected.append([caller, owner, site, line])
    meta['excluded'] = rejected
