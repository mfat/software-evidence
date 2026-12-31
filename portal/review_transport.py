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


def collect(path, model, local_nodes, extra):
    attrs = defaultdict(set)
    work = []
    for key, fn in model[4].items():
        cls = key.split('.')[0] if key.count('.') == 1 and key.split('.')[0] in model[3] else ''
        params = fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs
        known = {a.arg: imported(model, dotted(a.annotation)) for a in params}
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
                    attrs[cls, name].add(imported(model, dotted(n.annotation)))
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
