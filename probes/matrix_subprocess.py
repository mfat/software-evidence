"""Exercise the common subprocess contract of pinned SSH Pilot credential helpers."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from pathlib import Path
import sys
from textwrap import dedent
from types import SimpleNamespace
from typing import NamedTuple


class Profile(NamedTuple):
    program: str
    variadic: bool
    payload_key: str
    extra_env: tuple[tuple[str, str], ...] = ()
    session: bool = False
    forwarded_keys: tuple[str, ...] = ()


# The complete file and line range are pinned by the portal. The selected bytes
# must independently match a reviewed function body here before compilation.
PROFILES = {
    '2204a5602c90b06ced21c924633197abfc08d59a4d92e5cb78f733a887194505':
        Profile('pass', False, 'input_text'),
    'd7fa835177919e98e32852f2ced9384f6cfd956b21aedc6edac5f72ac20fd138':
        Profile('bw', False, 'input_bytes', (('EXTRA', 'fixture'),), session=True),
    'a906cb8d33f61a4deaf5d4173dca8f8d0589c0e1c93c9b5f7f933799458fa745':
        Profile('rbw', True, 'input_text', (('PINENTRY_USER_DATA', 'fixture'),),
                forwarded_keys=('PINENTRY_USER_DATA',)),
}
PAYLOAD = 'sample π\nsecond line'
RESPONSES = ('success', 'nonzero', 'os_error', 'timeout')


class TimeoutExpired(Exception):
    pass


def cases(profile):
    # The simple interface also checks empty and single-line inputs. The two
    # forwarding interfaces instead vary whether descriptors were supplied.
    payloads = (None, PAYLOAD) if profile.extra_env else (None, '', 'sample', PAYLOAD)
    descriptors = ((), (41, 42)) if profile.extra_env else ((),)
    for (p, payload), (d, fds), (r, reply) in product(
            enumerate(payloads), enumerate(descriptors), enumerate(RESPONSES)):
        indices = (p, d, r) if profile.extra_env else (p, r)
        yield tuple(map(str, indices)), (payload, fds, reply)


def check(code, profile, payload, fds, reply):
    args = ('sample', 'item with spaces')
    prefix = ('/fixture/bin/' + profile.program,)
    original = {'BASE': 'fixture'}
    expected_env = dict(original, **dict(profile.extra_env))
    params = {}
    if profile.extra_env:
        params['extra_env'] = dict(profile.extra_env)
    if profile.session:
        expected_env['BW_SESSION'] = params['token'] = 'fixture-session'
    encoded = payload.encode('utf-8') if payload is not None else None
    params[profile.payload_key] = encoded if profile.payload_key == 'input_bytes' else payload
    # An object identity check detects swallowed exceptions and fabricated results.
    result = SimpleNamespace(returncode=int(reply == 'nonzero'))
    error = {'os_error': OSError(), 'timeout': TimeoutExpired()}.get(reply)
    events = []

    def prepare(argv, env, keys=()):
        events.append(('prepare', tuple(argv), dict(env), keys))
        return list(argv), fds

    def import_fixture(name, globals_, locals_, fromlist, level):
        if (name, fromlist, level) != ('platform_utils', ('inject_flatpak_host_env',), 1):
            raise ImportError
        return SimpleNamespace(inject_flatpak_host_env=prepare)

    def run(argv, **kwargs):
        env = kwargs.pop('env')
        events.append(('launch', tuple(argv), dict(env), kwargs))
        if error:
            raise error
        return result

    backend = SimpleNamespace(_bin=prefix[0], _argv_prefix=list(prefix), _TIMEOUT=120,
                              _bw_command=lambda cmd, env: prepare([*prefix, *cmd], env))
    scope = dict(__builtins__=dict(__import__=import_fixture, list=list, Exception=Exception),
                 os=SimpleNamespace(environ=original, close=lambda fd: events.append(('close', fd))),
                 time=SimpleNamespace(monotonic=lambda: 0),
                 subprocess=SimpleNamespace(run=run, TimeoutExpired=TimeoutExpired),
                 _system_ca_bundle=lambda: None, hidden_console_kwargs=lambda: {},
                 logger=SimpleNamespace(debug=lambda *values: None))
    exec(code, scope)
    positional = args if profile.variadic else (list(args),)
    try:
        observed = scope['_run'](backend, *positional, **params)
    except (OSError, TimeoutExpired) as caught:
        if caught is not error:
            return False
    else:
        if error or observed is not result:
            return False

    options = dict(input=encoded, capture_output=True, check=False, timeout=120)
    if fds:
        options['pass_fds'] = fds
    expected = []
    if profile.extra_env:
        expected.append(('prepare', prefix + args, expected_env, profile.forwarded_keys))
    expected.append(('launch', prefix + args, expected_env, options))
    expected.extend(('close', fd) for fd in fds)
    return events == expected and original == {'BASE': 'fixture'}


def main(args):
    raw = Path('reviewed.inc').read_bytes()
    profile = PROFILES.get(sha256(raw).hexdigest())
    if not profile:
        return 2
    options = dict(cases(profile))
    if args and args not in options:
        return 2
    code = compile(dedent(raw.decode('utf-8')), 'reviewed.inc', 'exec')
    selected = [options[args]] if args else options.values()
    return 0 if all(check(code, profile, *values) for values in selected) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main(tuple(sys.argv[1:])))
    except Exception:
        raise SystemExit(2)
