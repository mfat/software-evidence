"""Optional credential and plugin checks for the historical Python publisher."""

import ast

from . import curated_py, py_facts
from .py_facts import _IMPORT, _NET, _STORAGE, _is, _name, _plain, _ref

FACTS = dict(py_facts.FACTS)


def _add(category, name, assertion, check, limit):
    FACTS[f'py.{category}.{name}'] = (category, assertion, check, limit)


for _verb, _action in (('lookup', 'retrieve'), ('store', 'save'), ('delete', 'remove')):
    for _kind, _what, _check in (
        ('login', 'a login password', 'password_spec with a host expression and username'),
        ('plugin', 'a plugin secret', 'password_spec with a plugin-specific host and key'),
        ('profile', 'a profile secret', 'a manager factory call and a profile ID and account in _spec'),
    ):
        _extra = ' and a separate value argument' if _verb == 'store' else ''
        _add(
            'credentials',
            _kind + '-' + _verb,
            f'The manager receives a request to {_action} {_what}.',
            f'Inspect {_verb} for {_check}{_extra}.',
            _STORAGE,
        )
for _kind, _key in (('password', 'connection ID'), ('passphrase', 'key path')):
    _add(
        'credentials',
        _kind + '-lookup',
        f'The {_kind} lookup receives a {_key}.',
        f'Inspect the {_kind} lookup call for a single {_key} argument.',
        _STORAGE,
    )
    _add(
        'credentials',
        _kind + '-store',
        f'The {_kind} save request passes a {_key} and a separate value.',
        f'Inspect the {_kind} storage call for a {_key} followed by the value.',
        _STORAGE,
    )
_add(
    'credentials',
    'session-clear',
    'The call requests removal of a session password by connection ID.',
    'Check the single connection ID argument to clear_session_connection_password.',
    'This call does not establish deletion from a persistent store or erasure of other copies.',
)
_add(
    'network',
    'askpass-path',
    'The prompt listener receives a socket path as its bind address.',
    'Check for the string form of the askpass socket path in the listener bind call.',
    _NET,
)
_add(
    'network',
    'askpass-listen',
    'The prompt listener uses a queue limit as its requested backlog.',
    'Check that the listen call receives askpass_queue_limit.',
    _NET,
)
_add(
    'network',
    'framed-answer',
    'The send request prefixes the answer bytes with their packed length.',
    'Compare the variable used in the packed length with the variable converted to bytes for sendall.',
    'This describes local message framing. It does not establish the recipient’s identity or successful delivery.',
)
_add(
    'plugin',
    'builtin-package',
    'The import request names the built-in plugin package variable.',
    'Check that importlib.import_module takes BUILTIN_PACKAGE as its sole argument.',
    _IMPORT,
)
_add(
    'plugin',
    'builtin-child',
    'The import request combines the built-in package with a child name.',
    'Inspect the formatted module name for BUILTIN_PACKAGE, a dot and child.name.',
    _IMPORT,
)


def _credentials(call, symbol, aliases, kw):
    base = py_facts._credentials(call, symbol, aliases, kw)
    if base or call.keywords or not call.args:
        return base
    first = call.args[0]
    owner, _, action = symbol.rpartition('.')
    if action in {'lookup', 'store', 'delete'}:
        if len(call.args) != (2 if action == 'store' else 1) or not _plain(first, 2):
            return
        key, account = first.args
        if (
            owner == 'self._secret_manager_factory()'
            and isinstance(call.func, ast.Attribute)
            and _plain(call.func.value, 0)
            and _name(first.func, aliases) == 'self._spec'
            and _name(key, aliases) == 'profile_id'
            and _name(account, aliases) == 'account'
        ):
            return 'profile-' + action
        if owner not in {'manager', 'secret_manager', 'self._secret_manager'} or _ref(
            first.func, aliases
        ).lstrip('.') not in {'secret_storage.password_spec', 'sshpilot.secret_storage.password_spec'}:
            return
        if (
            _plain(key, 1)
            and _name(key.func, aliases) == 'self._plugin_secret_host'
            and _name(key.args[0], aliases) == 'plugin_id'
            and _name(account, aliases) == 'key'
        ):
            return 'plugin-' + action
        if _name(key, aliases) in {'host', 'key_host', 'canonical'} and _name(account, aliases) in {
            'user',
            'username',
        }:
            return 'login-' + action
        return
    arg = _name(first, aliases)
    if arg == 'connection_id':
        if symbol == 'self.clear_session_connection_password' and _plain(call, 1):
            return 'session-clear'
        if symbol in {
            'self._password_lookup',
            'self._profile_password_lookup',
            'self.lookup_connection_password',
        } and _plain(call, 1):
            return 'password-lookup'
        if symbol == 'self._password_store' and _plain(call, 2):
            return 'password-store'
    if arg in {'key_path', 'item.key'}:
        if symbol.lstrip('.') in {
            'self._passphrase_lookup',
            'askpass_utils.lookup_passphrase',
            'sshpilot.askpass_utils.lookup_passphrase',
        } and _plain(call, 1):
            return 'passphrase-lookup'
        if symbol.lstrip('.') in {
            'self._passphrase_store',
            'askpass_utils.store_passphrase',
            'sshpilot.askpass_utils.store_passphrase',
        } and _plain(call, 2):
            return 'passphrase-store'


def _network(call, symbol, aliases, kw):
    base = py_facts._network(call, symbol, aliases, kw)
    if base:
        return base
    args = call.args
    if (
        symbol == 'self._askpass_listener.bind'
        and _plain(call, 1)
        and _plain(args[0], 1)
        and _name(args[0].func, aliases) == 'str'
        and _name(args[0].args[0], aliases) == 'self._askpass_socket_path'
    ):
        return 'askpass-path'
    if (
        symbol == 'self._askpass_listener.listen'
        and _plain(call, 1)
        and _name(args[0], aliases) == 'askpass_queue_limit'
    ):
        return 'askpass-listen'
    if symbol == 'transport.sendall' and _plain(call, 1) and isinstance(args[0], ast.BinOp):
        packed, data = args[0].left, args[0].right
        if (
            isinstance(args[0].op, ast.Add)
            and _plain(packed, 1)
            and _plain(data, 1)
            and _name(packed.func, aliases) == '_ASKPASS_LENGTH.pack'
            and _plain(packed.args[0], 1)
            and _name(packed.args[0].func, aliases) == 'len'
            and _name(data.func, aliases) == 'bytes'
            and _name(packed.args[0].args[0], aliases) == _name(data.args[0], aliases) == 'secret'
        ):
            return 'framed-answer'


def _plugin(call, symbol, aliases, kw):
    if not _plain(call, 1):
        return
    arg = call.args[0]
    if (
        symbol == 'spec.loader.exec_module'
        and _name(call.func, aliases) == symbol
        and isinstance(arg, ast.Name)
        and arg.id == 'module'
    ):
        return 'exec-module'
    if symbol != 'importlib.import_module' or _ref(call.func, aliases) != symbol:
        return
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value:
        return 'literal'
    if isinstance(arg, ast.Name) and arg.id == 'BUILTIN_PACKAGE':
        return 'builtin-package'
    if isinstance(arg, ast.JoinedStr) and len(arg.values) == 3:
        left, sep, right = arg.values
        if (
            _is(sep, '.')
            and all(
                isinstance(v, ast.FormattedValue) and v.conversion == -1 and v.format_spec is None
                for v in (left, right)
            )
            and _name(left.value, aliases) == 'BUILTIN_PACKAGE'
            and _name(right.value, aliases) == 'child.name'
        ):
            return 'builtin-child'


def facts(text, calls):
    checks = {**py_facts._CHECKS, 'credentials': _credentials, 'network': _network, 'plugin': _plugin}
    return py_facts.facts(text, calls, checks=checks, extension=curated_py.extra)
