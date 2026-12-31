"""Narrow, reproducible source facts about arguments at selected C call sites.

Each pattern is a complete call, optionally with neighboring control tokens.
Unknown or edited expressions do not inherit a fact. Only rule IDs leave this
pass. It neither evaluates C nor exposes arbitrary source arguments.
"""
from bisect import bisect_right
import re

from .c_inventory import _tokens


FACTS = {}
_PATTERNS = {}


def _words(source):
    return tuple(token for token, _ in _tokens(source))


def _rule(key, category, statement, check, limitation, *calls, before='', after=''):
    FACTS[key] = (category, statement, check, limitation)
    for call in calls:
        pattern = _words(call)
        _PATTERNS.setdefault(pattern[0], []).append((key, pattern, _words(before), _words(after)))


_rule('c.process.probe', 'process',
      'The process check uses signal number zero, which requests a check without delivering a signal.',
      'Check the second argument to kill for the integer literal 0.',
      'This check alone cannot distinguish all permission and process states.',
      'kill(pid, 0)')
_rule('c.bus.session', 'network',
      'The app asks for a synchronous connection to the session D-Bus.',
      'Check for G_BUS_TYPE_SESSION in the first argument of g_bus_get_sync.',
      'This identifies the requested bus. It does not show whether the service is available.',
      'g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, error)')
_rule('c.socket.listen', 'network',
      'The listener requests a stream socket with the default protocol for the supplied address.',
      'Check for G_SOCKET_TYPE_STREAM and G_SOCKET_PROTOCOL_DEFAULT in the listener call.',
      'These options do not identify the socket address, its reachability or a successful bind.',
      'g_socket_listener_add_address(G_SOCKET_LISTENER(service), address, G_SOCKET_TYPE_STREAM, '
      'G_SOCKET_PROTOCOL_DEFAULT, NULL, NULL, &error)')
_rule('c.socket.connect', 'network',
      'The client requests a connection without supplying a cancellation object or detailed error output.',
      'Check the address cast and both final NULL arguments to g_socket_client_connect.',
      'The destination and the reasons a connection might fail are outside this expression.',
      'g_socket_client_connect(client, G_SOCKET_CONNECTABLE(address), NULL, NULL)')
_rule('c.socket.ipv4', 'network',
      'The socket request specifies IPv4 and stream communication with protocol zero.',
      'Check all three socket arguments for AF_INET, SOCK_STREAM and 0.',
      'Socket creation does not determine a destination or establish a connection.',
      'socket(AF_INET, SOCK_STREAM, 0)')
_rule('c.plugin.python', 'plugin',
      'The plugin engine is asked to enable its Python loader.',
      'Check the second argument of peas_engine_enable_loader for the literal python.',
      'A loader request does not establish that a Python plugin was found or loaded.',
      'peas_engine_enable_loader(engine, "python")')
_rule('c.plugin.paths', 'plugin',
      'The engine receives the same directory for plugin modules and their data.',
      'Compare the two directory arguments to peas_engine_add_search_path.',
      'The directory contents and search results depend on the installation.',
      'peas_engine_add_search_path(engine, user_dir, user_dir)',
      'peas_engine_add_search_path(engine, plugins_dir, plugins_dir)')
_rule('c.plugin.load', 'plugin',
      'When enabled is true, the conditional requests a load of the selected plugin.',
      'Check both arms of the conditional for load and unload requests using the same engine and plugin info.',
      'The selected plugin and the result of its load are not determined here.',
      'peas_engine_load_plugin(engine, info)', before='if (enabled ?',
      after=': peas_engine_unload_plugin(engine, info))')
_rule('c.plugin.unload', 'plugin',
      'When enabled is false, the conditional requests unloading the selected plugin.',
      'Check that the unload request occupies the false branch and uses the same plugin info as the load request.',
      'This call cannot establish that the plugin stopped or reversed any earlier effects.',
      'peas_engine_unload_plugin(engine, info)', before='if (enabled ? peas_engine_load_plugin(engine, info) :',
      after=')')
# File modes belong to the portable source inventory. The curated topics do
# not include file access, so keep this vocabulary out of the curated catalog.
_FOPEN_MODES = {}
FOPEN_FACTS = {}
for _letter, _action, _meaning in (
        ('r', 'read', 'read access to an existing file'),
        ('w', 'write', 'write access, creating a file or truncating an existing one'),
        ('a', 'append', 'append mode, creating a file if needed and directing writes to its end')):
    _key = 'c.fopen.' + _action
    _FOPEN_MODES[f'"{_letter}"'] = _FOPEN_MODES[f'"{_letter}b"'] = _key
    FOPEN_FACTS[_key] = (
        'file-read' if _letter == 'r' else 'file-write',
        f'The literal mode passed to fopen requests {_meaning}.',
        f'Check that fopen has exactly two arguments and the second is "{_letter}" or "{_letter}b".',
        'This describes the standard C mode. The scanner does not resolve macros or shadowed names, '
        'identify the actual file or establish that the call ran or succeeded.')


def _fopen(words, i):
    """Recognize a simple path and one exact mode token. Never emit the path."""
    if i + 5 >= len(words) or words[i+1] != '(':
        return None
    path = words[i+2]
    comma = i+3
    if path.isidentifier():
        if words[comma] in ('.', '->') and words[comma+1].isidentifier():
            comma += 2
    elif len(path) < 2 or not path.startswith('"') or not path.endswith('"'):
        return None
    if comma+2 >= len(words) or words[comma] != ',' or words[comma+2] != ')':
        return None
    key = _FOPEN_MODES.get(words[comma+1])
    return (key, comma+2) if key else None


def facts(text: str, calls: list[dict], *, portable=False, patterns=None, catalog=None) -> dict:
    """Match whole call token sequences at the supplied physical coordinates."""
    patterns = _PATTERNS if patterns is None else patterns
    catalog = FACTS if catalog is None else catalog
    symbols = patterns.keys() | {'fopen'} if portable else patterns
    wanted = {}
    for call in calls:
        symbol = call.get('symbol')
        if symbol not in symbols:
            continue
        if any(type(call.get(k)) is not int or call[k] < 1 for k in ('line', 'column', 'end')):
            continue
        wanted[call['line'], call['column'], symbol] = call
    if not wanted:
        return {}
    tokens = list(_tokens(text))
    words = tuple(t[0] for t in tokens)
    lines = [0] + [m.end() for m in re.finditer('\n', text)]
    matches = {}
    for i, (symbol, offset) in enumerate(tokens):
        if symbol not in symbols:
            continue
        line = bisect_right(lines, offset)
        key = (line, offset - lines[line - 1] + 1, symbol)
        call = wanted.get(key)
        if call is None:
            continue
        if symbol == 'fopen':
            match = _fopen(words, i)
            if match:
                fact_id, close = match
                if (call.get('category') == FOPEN_FACTS[fact_id][0]
                        and bisect_right(lines, tokens[close][1]) == call['end']
                        and '#' not in text[offset:tokens[close][1]]):
                    matches[key] = fact_id
            continue
        for fact_id, pattern, before, after in patterns[symbol]:
            stop = i + len(pattern)
            if (call.get('category') != catalog[fact_id][0] or
                    i < len(before) or words[i-len(before):i] != before or
                    words[i:stop] != pattern or words[stop:stop+len(after)] != after or
                    bisect_right(lines, tokens[stop-1][1]) != call['end']):
                continue
            matches[key] = fact_id
            break
    return matches
