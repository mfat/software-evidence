"""Run SSH Pilot 6.6.10's KeyringBackend lookup with an in-memory service."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from pathlib import Path
import sys
from textwrap import dedent
from types import SimpleNamespace

EXCERPT = 'ca63c486b5d3404ce8541715bbf6739b75c1ff274ea28ef4dfb2fee839fe4962'
ACCOUNTS = ('first', 'second')
STATES = ('found', 'missing', 'unavailable', 'error')


def check(code, account, state):
    calls = []
    service = 'sample service'
    accounts = {'first': 'sample A', 'second': 'sample B'} if state == 'found' else {}

    def lookup(target, user):
        calls.append(('lookup', target, user))
        if state == 'error':
            raise RuntimeError('synthetic failure')
        return accounts.get(user)

    def provider():
        calls.append(('provider',))
        if state != 'unavailable':
            return SimpleNamespace(get_password=lookup)

    scope = dict(__builtins__={'Exception': Exception}, _get_keyring=provider,
                 logger=SimpleNamespace(debug=lambda *args: calls.append(('debug',))))
    exec(code, scope)
    spec = SimpleNamespace(keyring_service=service, keyring_account=account)
    value = scope['lookup'](None, spec)
    expected = [('provider',)]
    if state != 'unavailable':
        expected.append(('lookup', service, account))
    if state == 'error':
        expected.append(('debug',))
    return calls == expected and value == accounts.get(account)


def main(args):
    cases = {(str(a), str(b)): (account, state) for (a, account), (b, state)
             in product(enumerate(ACCOUNTS), enumerate(STATES))}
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
