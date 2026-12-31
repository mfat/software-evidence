"""Network operations backed by imported protocol and receiver types."""

import ast
from collections import defaultdict

from .review_public import imported
from .review_values import dotted

METHODS = {
    'asyncio.Transport': {'write', 'writelines', 'write_eof', 'abort', 'close'},
    'asyncio.WriteTransport': {'write', 'writelines', 'write_eof', 'abort', 'close'},
    'asyncio.DatagramTransport': {'sendto', 'abort', 'close'},
    'asyncio.StreamWriter': {'write', 'writelines', 'write_eof', 'close', 'drain'},
    'asyncio.StreamReader': {'read', 'readline', 'readexactly', 'readuntil'},
    'socket.socket': {
        'send',
        'sendall',
        'sendto',
        'recv',
        'recvfrom',
        'bind',
        'listen',
        'connect',
        'accept',
        'shutdown',
        'close',
    },
}


def protocol(model, node):
    """Read forward annotations without evaluating expressions or importing modules."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if len(node.value) > 512:
            return ''
        try:
            node = ast.parse(node.value, mode='eval').body
        except (ValueError, SyntaxError, RecursionError):
            return ''
    if isinstance(node, ast.Subscript) and imported(model, dotted(node.value)) == 'typing.Optional':
        node = node.slice
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        if isinstance(node.right, ast.Constant) and node.right.value is None:
            node = node.left
        elif isinstance(node.left, ast.Constant) and node.left.value is None:
            node = node.right
    if isinstance(node, (ast.Name, ast.Attribute)):
        return imported(model, dotted(node))
    return ''


def collect(path, model, local_nodes, extra):
    attrs = defaultdict(set)
    work = []
    for key, fn in model[4].items():
        cls = key.split('.')[0] if key.count('.') == 1 and key.split('.')[0] in model[3] else ''
        params = fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs
        known = {a.arg: protocol(model, a.annotation) for a in params}
        nodes = list(local_nodes(fn))
        for n in nodes:
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                known.pop(n.id, None)
        for n in nodes:
            if not cls:
                continue
            if isinstance(n, ast.AnnAssign):
                name = dotted(n.target)
                if name.startswith('self.'):
                    attrs[cls, name].add(protocol(model, n.annotation))
                    if n.value and not (isinstance(n.value, ast.Constant) and n.value.value is None):
                        attrs[cls, name].add(known.get(dotted(n.value)))
            if isinstance(n, (ast.Assign, ast.AugAssign, ast.Delete)):
                for t in n.targets if isinstance(n, (ast.Assign, ast.Delete)) else [n.target]:
                    name = dotted(t)
                    if name.startswith('self.'):
                        attrs[cls, name].add(
                            known.get(dotted(n.value)) if isinstance(n, ast.Assign) else None
                        )
        work.append((cls, known, nodes))
    for cls, known, nodes in work:
        for n in nodes:
            if not isinstance(n, ast.Call):
                continue
            name = dotted(n.func)
            receiver, _, method = name.rpartition('.')
            types = attrs.get((cls, receiver), ())
            kind = next(iter(types)) if len(types) == 1 and 'self' in known else known.get(receiver)
            if method in METHODS.get(kind, ()):
                extra.append([path, n.lineno, n.col_offset, name, 'network'])
