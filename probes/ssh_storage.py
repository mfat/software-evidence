"""Run nine release checks using synthetic secrets and in-memory services."""
from __future__ import annotations

import ast
from contextlib import nullcontext
from functools import partial
from hashlib import sha256
from pathlib import Path
import posixpath
import shlex
from types import SimpleNamespace as Box


STORE = 'src/sshpilot/secret_storage.py'
ASK = 'src/sshpilot/askpass_utils.py'
KEY = 'src/sshpilot/providers/file_key.py'
PINS = {
    STORE: 'bf445e5d4eb6b15f9e2442bdf7754f5d30e2a4f77d9b80b94ef092ef30d63de0',
    ASK: 'cf9dfe729d8ecac44762c91386a9b30a0ae12825d27941928e2e27b8c988e4b0',
    KEY: '43fb7804d051fe73ee5a52402ba9abf0c2579b3524cf4a06a659cdb0877a217d',
}
MARKER = 'synthetic-value'
HOME = '/fixture'
ALIAS = '~/.ssh/sample'
ABSOLUTE = HOME + '/.ssh/sample'


def sources():
    files = {}
    for name, digest in PINS.items():
        path = Path(name)
        if not path.is_file() or path.resolve() != Path.cwd() / name:
            raise ValueError
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError
        files[name] = raw
    return {path: ast.parse(raw, filename=path) for path, raw in files.items()}


def scope(tree, owner):
    if owner:
        tree, = (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == owner)
    return tree.body


def constant(tree, owner, name):
    value, = (n.value for n in scope(tree, owner) if isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))
    return ast.literal_eval(value)


def function(tree, qualified, *, imports=None, **bindings):
    # Only the named function is compiled. Module code and class bodies never run.
    owner, _, name = qualified.rpartition('.')
    node, = (n for n in scope(tree, owner) if isinstance(n, ast.FunctionDef) and n.name == name)

    def fake_import(module, globals, locals, fromlist, level):
        return (imports or {})[level, module]

    symbols = dict(__import__=fake_import, Exception=Exception, RuntimeError=RuntimeError,
                   ValueError=ValueError, getattr=getattr, bool=bool, callable=callable,
                   list=list, max=max, ord=ord, set=set, str=str)
    namespace = dict(__builtins__=symbols, **bindings)
    exec(compile(ast.Module(body=[node], type_ignores=[]), qualified, 'exec'), namespace)
    return namespace[name]


def discard(*args, **kwargs):
    pass


LOG = Box(debug=discard, error=discard, warning=discard)
DIRECTORY = 'fixture folder'
PIN = DIRECTORY + '/rbw-pin-' + '01' * 8
PREFIX = ['flatpak-spawn', '--host', 'bash', '-c']


def rbw_unlock(tree, record, *, write=discard, wipe=discard):
    # Simulate only the methods the caller needs. Neither rbw nor a shell is started.
    os = Box(path=Box(join=posixpath.join, dirname=posixpath.dirname),
             urandom=lambda size: b'\x01' * size)
    backend = Box(_argv_prefix=['rbw'], is_unlocked=lambda: False, _run=record,
                  _ensure_pinentry_helper=discard, _sweep_stale_pinfiles=discard,
                  _pinentry_helper_dir=lambda: DIRECTORY, _host_spawn_prefix=lambda: PREFIX[:2])
    backend._write_host_file = partial(write, backend)
    backend._wipe_file = partial(wipe, backend)
    return partial(function(tree, 'RbwBackend.unlock', os=os, logger=LOG), backend)


def pin_write(trees):
    tree = trees[STORE]

    def attempt(status, value):
        events = []

        def host(argv, **options):
            events.append((argv, options))
            return Box(returncode=status, stderr=b'')

        def vault(action, **kwargs):
            events.append((action, kwargs))
            return Box(returncode=0)

        write = function(tree, 'RbwBackend._write_host_file', subprocess=Box(run=host),
                         os=Box(path=Box(dirname=posixpath.dirname)), shlex=Box(quote=shlex.quote))
        unlock = rbw_unlock(tree, vault, write=write)
        return unlock(value), events

    script = ("set -euo pipefail\numask 077\nmkdir -p 'fixture folder'\n"
              f"rm -f -- '{PIN}'\ncat > '{PIN}'\nchmod 600 '{PIN}'\n")
    request = (PREFIX + [script], dict(input=MARKER.encode(), capture_output=True,
                                       check=False, timeout=30))
    return (attempt(0, MARKER) == (True, [request, ('unlock', dict(extra_env={'PINENTRY_USER_DATA': PIN})),
                                         ('sync', {})])
            and attempt(1, MARKER) == (False, [request])
            and attempt(0, '') == (False, []))


def pin_cleanup(trees):
    tree = trees[STORE]

    def attempt(result, value=MARKER):
        events = []

        def host(argv, **options):
            events.append((argv, options))
            return Box(returncode=0)

        def vault(action, **kwargs):
            events.append(action)
            if result == 'exception':
                raise RuntimeError
            return Box(returncode=result, stderr=b'')

        wipe = function(tree, 'RbwBackend._wipe_file', subprocess=Box(run=host),
                        shlex=Box(quote=shlex.quote))
        unlock = rbw_unlock(tree, vault, wipe=wipe)
        return unlock(value), events

    script = f"if [ -f '{PIN}' ]; then : > '{PIN}'; rm -f '{PIN}'; fi"
    cleanup = (PREFIX + [script], dict(capture_output=True, check=False, timeout=10))
    return (attempt(0) == (True, ['unlock', cleanup, 'sync'])
            and attempt(1) == (False, ['unlock', cleanup])
            and attempt('exception') == (False, ['unlock', cleanup])
            and attempt(0, '') == (False, []))


def stale_files(trees):
    tree = trees[STORE]
    events = []
    ages = {'rbw-pin-old': 301, 'rbw-pin-edge': 300, 'rbw-pin-new': 20, 'other': 900}

    def host(argv, **options):
        events.append((argv, options))

    def age(path):
        return 1000 - ages[posixpath.basename(path)]

    def listing(directory):
        events.append(('list', directory))
        return list(ages)

    os = Box(listdir=listing, path=Box(getmtime=age, join=posixpath.join))
    sweep = function(tree, 'RbwBackend._sweep_stale_pinfiles', os=os, logger=LOG,
                     time=Box(time=lambda: 1000), shlex=Box(quote=shlex.quote),
                     subprocess=Box(run=host))
    backend = Box(_pinentry_helper_dir=lambda: DIRECTORY, _host_spawn_prefix=lambda: PREFIX[:2],
                  _STALE_PINFILE_SECONDS=constant(tree, 'RbwBackend', '_STALE_PINFILE_SECONDS'),
                  _wipe_file=events.append)
    sweep(backend)
    script = "find 'fixture folder' -maxdepth 1 -type f -name 'rbw-pin-*' -mmin +5 -delete"
    if events != [(PREFIX + [script], dict(capture_output=True, check=False, timeout=10))]:
        return False
    events.clear()
    backend._host_spawn_prefix = lambda: None
    sweep(backend)
    return events == [('list', DIRECTORY), DIRECTORY + '/rbw-pin-old']


def askpass_route(trees):
    def attempt(backend, local, main):
        calls = []

        def query(route, key, answer):
            calls.append((route, key))
            return answer

        manager = Box(is_session_backed=lambda name: name == 'session')
        imports = {(1, 'secret_storage'): Box(get_secret_manager=lambda: manager)}
        resolve = function(trees[ASK], '_resolve_passphrase_for_askpass', imports=imports,
                           os=Box(environ={'SSHPILOT_SECRET_BACKEND': backend}),
                           _get_key_path_lookup_candidates=lambda path: [path],
                           lookup_passphrase=lambda key: query('local', key, local),
                           _lookup_via_main_app=lambda key, log: query('main', key, main))
        return resolve(ALIAS, discard), calls

    local, main = ('local', ALIAS), ('main', ALIAS)
    return (attempt('auto', 'first', 'second') == ('first', [local])
            and attempt('auto', '', MARKER) == (MARKER, [local, main])
            and attempt('session', 'first', 'second') == ('second', [main])
            and attempt('rbw', MARKER, '') == (MARKER, [main, local])
            and attempt('rbw', '', '') == (None, [main, local]))


def key_helpers(tree, manager):
    # All paths are strings. No home directory, filesystem or account database is read.
    path = Box(isabs=posixpath.isabs, basename=posixpath.basename, relpath=posixpath.relpath,
               realpath=lambda name: name, expanduser=lambda name: name.replace('~', HOME, 1))
    os = Box(curdir='.', path=path)
    home = function(tree, 'home_alias_for_path', os=os)
    normalize = function(tree, 'normalize_key_path_for_storage', os=os, home_alias_for_path=home)
    candidates = function(tree, 'key_path_lookup_candidates', os=os, home_alias_for_path=home,
                          normalize_key_path_for_storage=normalize)
    spec = function(tree, 'passphrase_spec', os=os, _pass_segment=function(tree, '_pass_segment'),
                    SecretSpec=Box, SERVICE_NAME=constant(tree, '', 'SERVICE_NAME'))
    storage = Box(get_secret_manager=lambda: manager, passphrase_spec=spec)
    return dict(imports={(1, 'secret_storage'): storage}, _get_key_path_lookup_candidates=candidates)


def cached_reply(trees):
    def attempt(backend, cached):
        calls = []

        def peek(account):
            calls.append(('peek', account))
            return cached.get(account)

        def lookup(path):
            calls.append(('lookup', path))
            return MARKER

        manager = Box(get_backend=lambda key: {'rbw': Box(peek=peek)}[key])
        resolve = function(trees[ASK], 'resolve_passphrase_for_ipc', **key_helpers(trees[STORE], manager),
                           os=Box(environ={'SSHPILOT_SECRET_BACKEND': backend}), lookup_passphrase=lookup,
                           _warm_passphrase_async=lambda key: calls.append(('schedule', key)))
        return resolve(ABSOLUTE), calls

    first, second = ('peek', ALIAS), ('peek', ABSOLUTE)
    return (attempt('rbw', {ALIAS: 'cached'}) == ('cached', [first])
            and attempt('rbw', {ABSOLUTE: 'cached'}) == ('cached', [first, second])
            and attempt('rbw', {}) == ('', [first, second, ('schedule', ABSOLUTE)])
            and attempt('auto', {}) == (MARKER, [('lookup', ABSOLUTE)]))


def shared_lookup(trees):
    pending, calls = [], []

    def worker(*, target, daemon):
        return Box(start=lambda: pending.append((target, daemon)))

    def lookup(path):
        calls.append(path)
        if len(calls) == 1:
            raise RuntimeError

    warm = function(trees[ASK], '_warm_passphrase_async', _warming_keys=set(),
                    _warming_lock=nullcontext(), threading=Box(Thread=worker), lookup_passphrase=lookup)
    other = '~/.ssh/second'
    warm(ALIAS)
    warm(ALIAS)
    warm(other)
    if calls or [flag for _, flag in pending] != [True, True]:
        return False
    try:
        pending.pop(0)[0]()
    except RuntimeError:
        pass
    warm(ALIAS)
    warm(other)
    if len(pending) != 2:
        return False
    pending.pop(0)[0]()
    pending.pop(0)[0]()
    warm(other)
    return calls == [ALIAS, other, ALIAS] and len(pending) == 1


def file_key_status(trees):
    def attempt(reply):
        calls = []

        def lookup(spec):
            calls.append(spec.keyring_account)
            if reply == 'error':
                raise RuntimeError
            return reply.get(spec.keyring_account, '')

        helper = function(trees[ASK], 'lookup_passphrase',
                          **key_helpers(trees[STORE], Box(lookup=lookup)))
        read = function(trees[KEY], 'FileKeyProvider._lookup_passphrase', logger=LOG,
                        imports={(2, 'askpass_utils'): Box(lookup_passphrase=helper)})
        status = function(trees[KEY], 'FileKeyProvider.has_stored_passphrase')
        provider = Box(_key_path=ABSOLUTE)
        provider._lookup_passphrase = partial(read, provider)
        return status(provider), calls

    return (attempt({ALIAS: MARKER}) == (True, [ALIAS])
            and attempt({ABSOLUTE: MARKER}) == (True, [ALIAS, ABSOLUTE])
            and attempt({}) == (False, [ALIAS, ABSOLUTE])
            and attempt('error') == (False, [ALIAS]))


def clear_key(trees):
    tree = trees[STORE]

    def attempt(selection, removed, path=ABSOLUTE):
        calls = []

        def delete(name, spec):
            pair = (name, spec.attributes['key_path'])
            calls.append(pair)
            return pair == removed

        backends = {name: Box(name=name, is_available=lambda: True, delete=partial(delete, name))
                    for name in ('libsecret', 'keyring', 'rbw')}
        manager = Box(_selected_name=lambda: selection, _backends=backends, _warned_unavailable=None,
                      _platform_default_order=lambda: ['libsecret', 'keyring'])
        for name in ('selected_backend', '_exclusive_backend', '_ordered_names', '_ordered_backends', 'delete'):
            method = function(tree, 'SecretManager.' + name, logger=LOG)
            setattr(manager, name, partial(method, manager))
        clear = function(trees[ASK], 'clear_passphrase', **key_helpers(tree, manager))
        return clear(path), calls

    local = [(name, path) for path in (ALIAS, ABSOLUTE) for name in ('libsecret', 'keyring')]
    vault = [('rbw', ALIAS), ('rbw', ABSOLUTE)]
    return (attempt('auto', local[0]) == (True, local)
            and attempt('rbw', vault[1]) == (True, vault)
            and attempt('rbw', local[0]) == (False, vault)
            and attempt('auto', None, '') == (False, []))


def sudo_account(trees):
    tree = trees[STORE]
    service = constant(tree, '', 'SERVICE_NAME')
    bindings = dict(SecretSpec=Box, SERVICE_NAME=service, _pass_segment=function(tree, '_pass_segment'))
    login = function(tree, 'password_spec', **bindings)
    sudo = function(tree, 'sudo_password_spec', **bindings)
    host, user = 'target.invalid', 'sample'
    account = user + '@' + host
    entries = {(service, account): 'login'}
    writes = []

    def write(name, key, secret):
        writes.append((name, key, secret))
        entries[name, key] = secret

    keyring = Box(set_password=write, get_password=lambda name, key: entries.get((name, key)))
    manager = Box()
    for name in ('store', 'lookup'):
        method = function(tree, 'KeyringBackend.' + name, _get_keyring=lambda: keyring, logger=LOG)
        setattr(manager, name, partial(method, manager))
    storage = Box(get_secret_manager=lambda: manager, password_spec=login, sudo_password_spec=sudo)
    modules = {(1, 'secret_storage'): storage}
    save = function(trees[ASK], 'store_sudo_password', imports=modules)
    read = function(trees[ASK], 'lookup_sudo_password', imports=modules)
    ssh = function(trees[ASK], 'lookup_ssh_password', imports=modules)
    return (save(host, user, MARKER) is True and save('', user, MARKER) is False
            and writes == [('sshPilot', 'sudo:' + account, MARKER)]
            and read(host, user) == MARKER and ssh(host, user) == 'login'
            and read(host, 'other') == '')


CASES = (
    ('rbw-host-write', pin_write),
    ('rbw-unlock-cleanup', pin_cleanup),
    ('rbw-stale-files', stale_files),
    ('askpass-key-order', askpass_route),
    ('rbw-cached-reply', cached_reply),
    ('rbw-lookup-retries', shared_lookup),
    ('file-key-status', file_key_status),
    ('passphrase-clear-scope', clear_key),
    ('sudo-keyring-account', sudo_account),
)


def main():
    try:
        trees = sources()
    except (OSError, SyntaxError, ValueError):
        return 2
    passed = True
    for case, check in CASES:
        try:
            ok = check(trees) is True
        except Exception:
            ok = False
        print(case, 'pass' if ok else 'fail')
        passed &= ok
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
