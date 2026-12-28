"""Run only the reviewed _default_request function with a synthetic transport."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace


class Response:
    status = 200
    headers = {'Test-Header': 'value'}

    def __init__(self):
        self.reads = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        self.reads += 1
        return b'synthetic reply'


def main():
    raw = Path('reviewed.inc').read_bytes()
    if sha256(raw).hexdigest() != 'd39f740a357a929fc41bb813577a9e82d505c60b83fd2becb4a0594445c42257':
        return 2

    calls = []

    def open_request(request, *, timeout):
        calls.append((request, timeout))
        return response

    # The function has no access to the network library or Python imports.
    transport = SimpleNamespace(Request=lambda url, method, headers: (url, method, headers),
                                urlopen=open_request)
    scope = dict(__builtins__={}, urllib=SimpleNamespace(request=transport))
    exec(compile(raw, 'reviewed.inc', 'exec'), scope)
    url = 'https://registry.invalid/test'
    for method, reads, body in [('HEAD', 0, b''), ('GET', 1, b'synthetic reply')]:
        response = Response()
        calls.clear()
        reply = scope['_default_request'](method, url, {'Accept': 'test'})
        if (calls != [((url, method, {'Accept': 'test'}), 15)] or response.reads != reads
                or reply != (200, {'test-header': 'value'}, body)):
            return 1
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(2)
