"""Observe SSH Pilot 6.6.10 password sync requests after a connection edit."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from pathlib import Path
import sys
from textwrap import dedent
from types import SimpleNamespace

EXCERPT = 'f41346286ac39acb981431b822dd79af8d6d59a9bcf18679c210377aa04342ad'
FLAGS = (True, False, None)
PASSWORDS = ('sample value', '')
MOVED = (False, True)
# Expected requests indexed by (edit flag, has text). A move is the sole override below.
ACTIONS = {(True, True): 'store', (True, False): 'delete',
           (False, True): None, (False, False): None,
           (None, True): 'store', (None, False): None}


def check(code, flag, password, moved):
    calls = []
    client = SimpleNamespace(
        store_connection_password=lambda request: calls.append(('store', request)),
        delete_connection_password=lambda request: calls.append(('delete', request)))
    scope = dict(__builtins__={'str': str, 'staticmethod': staticmethod},
                 StoreConnectionPasswordRequest=lambda **k: ('store', k),
                 DeleteConnectionPasswordRequest=lambda **k: ('delete', k))
    exec(code, scope)
    values = dict(password=password)
    if flag is not None:
        values['password_changed'] = flag
    previous = dict(previous_hostname='old.invalid', previous_username='sample', previous_port=2222)
    scope['_sync_password'](client, 'connection', values.copy(), identity_changed=moved, **previous)

    expected = ACTIONS[flag, bool(password)]
    if moved and flag is False and password:
        expected = 'store'
    if expected is None:
        return calls == []
    fields = dict(connection_id='connection', **previous)
    if expected == 'store':
        fields['password'] = password
    return calls == [(expected, (expected, fields))]


def main(args):
    cases = {(str(a), str(b), str(c)): (flag, password, moved)
             for (a, flag), (b, password), (c, moved)
             in product(enumerate(FLAGS), enumerate(PASSWORDS), enumerate(MOVED))}
    if args and args not in cases:
        return 2
    raw = Path('reviewed.inc').read_bytes()
    if sha256(raw).hexdigest() != EXCERPT:
        return 2
    code = compile(dedent(raw.decode('utf-8')), 'reviewed.inc', 'exec')
    selected = [cases[args]] if args else cases.values()
    return 0 if all(check(code, *inputs) for inputs in selected) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main(tuple(sys.argv[1:])))
    except Exception:
        raise SystemExit(2)
