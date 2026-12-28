"""Exercise only the SSH Pilot 6.6.10 Bitwarden version check, without launching a program."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from pathlib import Path
import sys
from types import SimpleNamespace

EXCERPT = '65c1f45ad4b0388c9183e7bad8ae26ee5cd94d329c0ed8e3ba7be2e6d56ad0eb'
ROUTES = (('/sample/bw',), ('flatpak-spawn', '--host', 'bw'))


class Timeout(Exception):
    pass


OUTCOMES = (0, 1, FileNotFoundError, Timeout, OSError)


def check(code, prefix, outcome):
    calls = []

    def run(argv, **kwargs):
        calls.append((tuple(argv), kwargs))
        if isinstance(outcome, int):
            return SimpleNamespace(returncode=outcome)
        raise outcome()

    # Mirror _BW_VERIFY_TIMEOUT from pinned platform_utils.py line 25. No real subprocess API.
    scope = dict(__builtins__={'FileNotFoundError': FileNotFoundError, 'OSError': OSError},
                 subprocess=SimpleNamespace(run=run, TimeoutExpired=Timeout),
                 hidden_console_kwargs=dict, _BW_VERIFY_TIMEOUT=20)
    exec(code, scope)
    original = list(prefix)
    accepted = scope['_verify_bw_argv'](original)
    expected = (prefix + ('--version',), dict(capture_output=True, text=True, timeout=20, check=False))
    return calls == [expected] and tuple(original) == prefix and accepted is (outcome == 0)


def main(args):
    cases = {(str(a), str(b)): (prefix, outcome) for (a, prefix), (b, outcome)
             in product(enumerate(ROUTES), enumerate(OUTCOMES))}
    if args and args not in cases:
        return 2
    raw = Path('reviewed.inc').read_bytes()
    if sha256(raw).hexdigest() != EXCERPT:
        return 2
    code = compile(raw, 'reviewed.inc', 'exec')
    selected = [cases[args]] if args else cases.values()
    return 0 if all(check(code, *inputs) for inputs in selected) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main(tuple(sys.argv[1:])))
    except Exception:
        raise SystemExit(2)
