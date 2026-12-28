"""Exercise SSH Pilot 6.6.10's registry helper against an in-memory transport."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from pathlib import Path
import sys
from types import SimpleNamespace

EXCERPT = 'd39f740a357a929fc41bb813577a9e82d505c60b83fd2becb4a0594445c42257'
METHODS = ('HEAD', 'GET')
STATUSES = (200, 401, 404)
HEADERS = (False, True)
BODY = b'synthetic response'


class Response:
    def __init__(self, status, headers):
        self.status = status
        self.headers = headers
        self.reads = 0
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def read(self):
        self.reads += 1
        return BODY


class HttpError(Exception):
    def __init__(self, status, headers):
        self.code = status
        self.headers = headers
        self.reads = 0

    def read(self):
        self.reads += 1
        return BODY


def check(code, method, status, with_headers):
    calls = []
    headers = {'X-Example': 'value'} if with_headers else {}
    response = Response(status, headers)
    failure = HttpError(status, headers or None)

    def open_request(request, *, timeout):
        calls.append((request, timeout))
        if status >= 400:
            raise failure
        return response

    request = SimpleNamespace(Request=lambda url, method, headers: (url, method, dict(headers)),
                              urlopen=open_request)
    # All imports are disabled. The selected function only sees synthetic services.
    scope = dict(__builtins__={}, urllib=SimpleNamespace(request=request, error=SimpleNamespace(HTTPError=HttpError)))
    exec(code, scope)
    url = 'https://registry.invalid/fixture'
    reply = scope['_default_request'](method, url, {'Accept': 'example'})
    expected_headers = {'x-example': 'value'} if with_headers else {}
    read_body = (method, status) == ('GET', 200)
    return (calls == [((url, method, {'Accept': 'example'}), 15)]
            and response.reads == int(read_body) and failure.reads == 0
            and response.closed is (status == 200)
            and reply == (status, expected_headers, BODY if read_body else b''))


def main(args):
    # Match exact strings before selecting any inputs. No user-provided text reaches the helper.
    cases = {tuple(map(str, (a, b, c))): (method, status, headers)
             for (a, method), (b, status), (c, headers) in
             product(enumerate(METHODS), enumerate(STATUSES), enumerate(HEADERS))}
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
