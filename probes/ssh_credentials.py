"""Probe five SSH Pilot credential decisions with in-memory substitutes only."""
from __future__ import annotations

import ast
from functools import partial
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as Box


DOCKER = 'src/sshpilot/plugins/builtin/docker_manager/page.py'
STORE = 'src/sshpilot/secret_storage.py'
ASKPASS = 'src/sshpilot/askpass_utils.py'
EDITOR = 'src/sshpilot/gtk/daemon_connection_services.py'
PROFILES = 'src/sshpilot/core/login_profiles/service.py'
PINS = {
    DOCKER: 'c0a119b1ddeb664a2750913964b70fd37374392ac0f023652211307464b195b8',
    STORE: 'bf445e5d4eb6b15f9e2442bdf7754f5d30e2a4f77d9b80b94ef092ef30d63de0',
    ASKPASS: 'cf9dfe729d8ecac44762c91386a9b30a0ae12825d27941928e2e27b8c988e4b0',
    EDITOR: '62d176eb90e66189f3bcb56b5b79bf4fae792639d7d64e6b97653ab4b2139238',
    PROFILES: '8aa8bb114505a6ea171a5309d8069e7ade9f57eacfad8ea1d8146a69435e6462',
}
MARKER = 'synthetic-login-value'


def sources():
    # Verify every complete input before parsing any application code.
    files = {}
    for name, digest in PINS.items():
        path = Path(name)
        if not path.is_file() or path.resolve() != Path.cwd() / name:
            raise ValueError
        data = path.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError
        files[name] = data
    return {path: ast.parse(raw, filename=path) for path, raw in files.items()}


def function(tree, qualified, *, imports=None, **globals_):
    # Compile only one named function. Never import the application or run a class body.
    owner, _, name = qualified.rpartition('.')
    if owner:
        tree, = (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == owner)
    node, = (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)

    def fake_import(module, globals, locals, fromlist, level):
        return (imports or {})[level, module]

    builtins = dict(__import__=fake_import, Exception=Exception, RuntimeError=RuntimeError,
                    staticmethod=staticmethod, getattr=getattr, bytearray=bytearray,
                    tuple=tuple, next=next, str=str, ord=ord)
    namespace = dict(__builtins__=builtins, **globals_)
    exec(compile(ast.Module(body=[node], type_ignores=[]), qualified, 'exec'), namespace)
    return namespace[name]


def discard(*args, **kwargs):
    pass


def docker_choice(trees):
    def attempt(choice):
        calls = []

        def save(request):
            calls.append(('save', request.connection_id, request.password))
            return choice != 'rejected'

        def session(request, password):
            calls.append(('session', request.connection_id, bytes(password)))
            return True

        def dialog(*, allow_store, on_store, **kwargs):
            if not allow_store:
                raise ValueError
            if choice in ('save', 'rejected'):
                on_store(MARKER)
            return '' if choice == 'cancel' else MARKER

        client = Box(
            get_capabilities=lambda: Box(supports=lambda capability: True),
            list_connections=lambda: [Box(nickname='target', id='id-1')],
            get_connection=lambda ident: Box(id=ident, authentication_method=Box(value='password')),
            has_connection_password=lambda ident: False,
            store_connection_password=save, set_session_connection_password=session,
        )
        modules = {
            (4, 'api.capabilities'): Box(Capability=Box(CONNECTIONS_SECRETS_STATUS_READ=1,
                                                        CONNECTIONS_SECRETS_WRITE=2)),
            (4, 'api.models.connections'): Box(StoreConnectionPasswordRequest=Box,
                                               SetSessionConnectionPasswordRequest=Box),
            (4, 'window'): Box(show_ssh_password_dialog=dialog),
        }
        page = Box(ctx=Box(daemon_client=lambda: client), _is_local=lambda nick: False,
                   _ssh_auth_blocked=set())
        ensure = function(trees[DOCKER], 'DockerConsolePage._ensure_ssh_password',
                          imports=modules, logger=Box(debug=discard), _=str)
        return ensure(page, 'target'), calls, page._ssh_auth_blocked

    saved = [('save', 'id-1', MARKER)]
    return (attempt('save') == (True, saved, set())
            and attempt('session') == (True, [('session', 'id-1', MARKER.encode())], set())
            and attempt('cancel') == (False, [], {'target'})
            and attempt('rejected') == (False, saved, {'target'}))


def libsecret_fallback(trees):
    tree = trees[STORE]
    logger = Box(error=discard, debug=discard, warning=discard)
    spec = Box(attributes={'type': 'ssh_password'}, label='test entry')

    def attempt(selection, broken):
        writes = []

        def write(*args):
            writes.append(args)
            if broken:
                raise RuntimeError

        def fallback(entry, secret):
            writes.append((entry, secret))
            return True

        fake = Box(COLLECTION_DEFAULT='default', password_store_sync=write)
        first = Box(name='libsecret', is_available=lambda: True)
        first.store = partial(function(tree, 'LibSecretBackend.store', _get_secret=lambda: fake,
                                       get_schema=lambda: 'schema', logger=logger), first)
        second = Box(name='second', store=fallback)
        # Supply an available pair. The release chooses which stores to try.
        manager = Box(_selected_name=lambda: selection, _backends={'libsecret': first},
                      _warned_unavailable=None, _ordered_backends=lambda: [first, second])
        for name in ('selected_backend', '_exclusive_backend', '_store_backends', 'store'):
            method = function(tree, 'SecretManager.' + name, logger=logger)
            setattr(manager, name, partial(method, manager))
        return manager.store(spec, MARKER), writes

    expected = ('schema', spec.attributes, 'default', spec.label, MARKER, None)
    return (attempt('libsecret', False) == (True, [expected])
            and attempt('libsecret', True) == (False, [expected])
            and attempt('auto', True) == (True, [expected, (spec, MARKER)])
            and attempt('auto', False) == (True, [expected]))


def askpass_order(trees):
    looked_up = []

    def lookup(spec):
        looked_up.append((spec.keyring_account, spec.attributes['type']))
        return MARKER if spec.keyring_account == 'user@second.invalid' else ''

    store = trees[STORE]
    service, = (n.value.value for n in store.body if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == 'SERVICE_NAME' for t in n.targets))
    spec = function(store, 'password_spec', SecretSpec=Box, SERVICE_NAME=service,
                    _pass_segment=function(store, '_pass_segment'))
    modules = {(1, 'secret_storage'): Box(password_spec=spec, get_secret_manager=lambda: Box(lookup=lookup))}
    ask = function(trees[ASKPASS], 'lookup_ssh_password', imports=modules)
    # No path or file functions are exposed. The fake environment has no staged file.
    env = dict(SSHPILOT_PASSWORD_USER='user',
               SSHPILOT_PASSWORD_HOSTS='first.invalid\nsecond.invalid\nthird.invalid')
    resolve = function(trees[ASKPASS], '_resolve_askpass_password', os=Box(environ=env),
                       lookup_ssh_password=ask, _lookup_session_password_via_main_app=lambda sid, log: 'session')
    if resolve(discard) != MARKER or looked_up != [
            ('user@first.invalid', 'ssh_password'), ('user@second.invalid', 'ssh_password')]:
        return False
    looked_up.clear()
    env['SSHPILOT_SESSION_PASSWORD_ID'] = 'test-id'
    if resolve(discard) != 'session' or looked_up:
        return False
    del env['SSHPILOT_SESSION_PASSWORD_ID'], env['SSHPILOT_PASSWORD_USER']
    return resolve(discard) is None and not looked_up


def clear_password(trees):
    sync = function(trees[EDITOR], 'DaemonConnectionServices._sync_password',
                    StoreConnectionPasswordRequest=Box, DeleteConnectionPasswordRequest=Box)
    previous = dict(previous_hostname='old.invalid', previous_username='user', previous_port=22)

    def update(**values):
        calls = []
        client = Box(delete_connection_password=lambda req: calls.append(('delete', vars(req))),
                     store_connection_password=lambda req: calls.append(('store', vars(req))))
        sync(client, 'updated', values, **previous)
        return calls

    request = dict(connection_id='updated', **previous)
    return (update(password='', password_changed=True) == [('delete', request)]
            and update() == [] and update(password='', password_changed=False) == []
            and update(password=MARKER, password_changed=True) == [('store', dict(request, password=MARKER))])


def profile_backup(trees):
    calls, warnings = [], []

    def lookup(profile, account):
        calls.append((profile, account))
        if (profile, account) == ('one', 'sudo'):
            raise RuntimeError
        return {('one', 'login'): MARKER, ('two', 'sudo'): 'synthetic-sudo'}.get((profile, account), '')

    backup = function(trees[PROFILES], 'LoginProfileService.backup_secrets',
                      PROFILE_PASSWORD_ACCOUNT='login', PROFILE_SUDO_ACCOUNT='sudo',
                      logger=Box(warning=warnings.append))
    service = Box(_secret_store=Box(lookup=lookup), list_profiles=lambda: [Box(id='one'), Box(id='two')])
    values = backup(service)
    service._secret_store = None
    return (values == (('one', 'login', MARKER), ('two', 'sudo', 'synthetic-sudo'))
            and backup(service) == () and len(warnings) == 1
            and calls == [('one', 'login'), ('one', 'sudo'), ('two', 'login'), ('two', 'sudo')])


CASES = (
    ('docker-password-choice', docker_choice),
    ('libsecret-write-fallback', libsecret_fallback),
    ('askpass-login-order', askpass_order),
    ('connection-clear-password', clear_password),
    ('profile-backup-secrets', profile_backup),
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
