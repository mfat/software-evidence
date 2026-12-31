"""Opt-in application helper patterns used by the historical publisher."""

from . import py_inventory
from .py_inventory import _name

RULES = py_inventory.RULES


def extra(call, symbol, aliases):
    owner, _, method = symbol.rpartition('.')
    receiver = owner.rsplit('.', 1)[-1].lower().lstrip('_')
    if method.lstrip('_') in {'write_ssh_config', 'read_ssh_config'}:
        return 'config', 'py.config'
    if method in {'store', 'lookup', 'delete'}:
        spec = _name(call.args[0], aliases) if call.args else ''
        if receiver in {
            'secret_manager',
            'get_secret_manager()',
            'secret_manager_factory()',
            'secret_store',
            'keyring',
        } or spec.endswith(
            ('password_spec()', 'passphrase_spec()', 'secret_spec()', 'credential_spec()')
        ):
            return 'credentials', 'py.secret'
    if method.lstrip('_') in {
        'password_store',
        'passphrase_store',
        'password_lookup',
        'passphrase_lookup',
        'profile_password_lookup',
        'lookup_connection_password',
        'store_connection_password',
        'delete_connection_password',
        'store_passphrase',
        'lookup_passphrase',
        'forget_passphrase',
        'set_session_connection_password',
        'clear_session_connection_password',
    } or (
        receiver == 'secret'
        and method.startswith(('password_store', 'password_lookup', 'password_clear'))
    ):
        return 'credentials', 'py.secret'


def scan(path, text):
    return py_inventory.scan(path, text, extension=extra)
