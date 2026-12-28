"""Test SSH Pilot 6.6.10 exact-length reads with a synthetic byte stream."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from pathlib import Path
import sys
from types import SimpleNamespace

EXCERPT = '38dfe91c15db95f31cb2e6e4ef59e70fc38cf4405ca3717d338c8ede0fdd84bd'
ALLOW_CLOSE = (True, False)
# A complete read leaves the next message untouched. A final empty chunk signals closure.
STREAMS = (((b'abcd', b'next'), [4]), ((b'a', b'bc', b'd', b'next'), [4, 3, 1]),
           ((b'',), [4]), ((b'ab', b''), [4, 2]))


class InvalidFrame(Exception):
    pass


def check(code, allow_close, stream):
    chunks, expected = stream
    pending = list(chunks)
    calls = []

    def receive(size):
        calls.append(size)
        return pending.pop(0)

    scope = dict(__builtins__={'bytearray': bytearray, 'bytes': bytes, 'len': len, 'EOFError': EOFError},
                 FramingError=InvalidFrame, ErrorCode=SimpleNamespace(INVALID_FRAME='invalid'))
    exec(code, scope)
    try:
        got = scope['_receive_exact'](SimpleNamespace(recv=receive), 4, allow_clean_close=allow_close)
    except EOFError:
        correct = chunks == (b'',) and allow_close and pending == []
    except InvalidFrame as exc:
        correct = (chunks[-1] == b'' and (len(chunks) > 1 or not allow_close) and pending == []
                   and exc.args == ('invalid', 'The transport connection closed during a frame'))
    else:
        correct = type(got) is bytes and got == b'abcd' and pending == [b'next']
    return calls == expected and correct


def main(args):
    cases = {(str(a), str(b)): (allow_close, stream) for (a, allow_close), (b, stream)
             in product(enumerate(ALLOW_CLOSE), enumerate(STREAMS))}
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
