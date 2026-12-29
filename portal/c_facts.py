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


_rule('c.launch.local', 'process',
      'The terminal launcher receives a command, child environment, working directory and terminal dimensions.',
      'Compare the first three arguments with command, env and cwd, then check the column and row getters.',
      'The call does not establish which command runs or what the environment contains.',
      'gtk_ghostty_pty_spawn(command, (const char * const *) env, cwd, '
      'gtk_ghostty_terminal_get_columns(self->terminal), gtk_ghostty_terminal_get_rows(self->terminal), &error)')
_rule('c.launch.host', 'process',
      'The pane passes the command, terminal environment and saved working directory to the host launcher.',
      'Check that flick_host_spawn receives command, term_env and self->spawn_cwd before the terminal dimensions.',
      'The host may select a shell when no explicit command is supplied. This call does not establish success.',
      'flick_host_spawn(command, (const char * const *) term_env, self->spawn_cwd, '
      'gtk_ghostty_terminal_get_columns(self->terminal), gtk_ghostty_terminal_get_rows(self->terminal), &error)')
_rule('c.launch.separate', 'process',
      'The launcher requests a new process using the explicit --new-process argument.',
      'Look for program, the literal option and the terminating NULL in the spawn call.',
      'The executable path and whether the launch succeeds depend on earlier setup and the host.',
      'g_subprocess_launcher_spawn(launcher, &error, program, "--new-process", NULL)')
_rule('c.process.probe', 'process',
      'The process check uses signal number zero, which requests a check without delivering a signal.',
      'Check the second argument to kill for the integer literal 0.',
      'This check alone cannot distinguish all permission and process states.',
      'kill(pid, 0)')
_rule('c.process.folder', 'process',
      'The host inspection asks for the working directory and omits the busy and program outputs.',
      'Check that flick_host_inspect receives two NULL output slots before the address of cwd.',
      'Whether the host returns a directory is outside this call.',
      'flick_host_inspect(pty, NULL, NULL, &cwd)')
_rule('c.process.busy', 'process',
      'The host inspection asks for busy status and passes a program output slot, omitting the working directory.',
      'Look for &busy, program and a final NULL in the call to flick_host_inspect.',
      'The program pointer may itself be null. The call cannot predict what the host reports.',
      'flick_host_inspect(pty, &busy, program, NULL)')

_rule('c.bus.session', 'network',
      'The app asks for a synchronous connection to the session D-Bus.',
      'Check for G_BUS_TYPE_SESSION in the first argument of g_bus_get_sync.',
      'This identifies the requested bus. It does not show whether the service is available.',
      'g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, error)')
_rule('c.bus.shell', 'network',
      'The HostCommand request chooses the supplied argument vector when present, otherwise the fallback shell vector.',
      'Inspect the HostCommand method, the argv and argv[0] checks, the user_shell fallback and the two argument maps.',
      'The request does not establish which program the host starts or whether it accepts the request.',
      'g_dbus_connection_call_with_unix_fd_list_sync(connection, FLATPAK_BUS, FLATPAK_PATH, '
      'FLATPAK_IFACE, "HostCommand", g_variant_new("(^ay^aay@a{uh}@a{ss}u)", '
      'cwd != NULL ? cwd : g_get_home_dir(), argv != NULL && argv[0] != NULL ? argv : user_shell, '
      'g_variant_builder_end(&fd_map), g_variant_builder_end(&env_map), (guint32) WATCH_BUS), '
      'G_VARIANT_TYPE("(u)"), G_DBUS_CALL_FLAGS_NONE, -1, fds, NULL, NULL, error)')
_rule('c.bus.inspect', 'network',
      'A separate HostCommand request specifies the root directory as its working directory and an inspection timeout.',
      'Check the slash literal, argv, the file descriptor and environment maps, and INSPECT_TIMEOUT_MS.',
      'The timeout value and the contents of the argument vector are defined elsewhere.',
      'g_dbus_connection_call_with_unix_fd_list_sync(bus, FLATPAK_BUS, FLATPAK_PATH, '
      'FLATPAK_IFACE, "HostCommand", g_variant_new("(^ay^aay@a{uh}@a{ss}u)", "/", argv, '
      'g_variant_builder_end(&fd_map), g_variant_builder_end(&env_map), (guint32) WATCH_BUS), '
      'G_VARIANT_TYPE("(u)"), G_DBUS_CALL_FLAGS_NONE, INSPECT_TIMEOUT_MS, fds, NULL, NULL, NULL)')
_rule('c.bus.hangup', 'network',
      'The app asks the host to send SIGHUP to a process group through D-Bus.',
      'Check the HostCommandSignal method and the message fields pid, SIGHUP and TRUE.',
      'This request does not establish delivery or how the processes respond.',
      'g_dbus_connection_call(bus, FLATPAK_BUS, FLATPAK_PATH, FLATPAK_IFACE, "HostCommandSignal", '
      'g_variant_new("(uub)", pid, (guint32) SIGHUP, TRUE), NULL, G_DBUS_CALL_FLAGS_NONE, -1, NULL, NULL, NULL)')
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
_rule('c.socket.dispatch', 'network',
      'The listener receives the application ID and the application command-line handler.',
      'Look for g_application_get_application_id(app) and the flick_application_command_line callback.',
      'This registration does not establish that any request arrived or ran.',
      'flick_instance_listen(g_application_get_application_id(app), app, flick_application_command_line)')
_rule('c.socket.forward', 'network',
      'The forwarding request includes launch arguments, options, platform data and a place for the exit status.',
      'Check the argument array, both variant builders and the exit_status argument.',
      'The exact contents of the options and platform data require inspecting their construction.',
      'flick_instance_forward(g_application_get_application_id(G_APPLICATION(self)), '
      'g_variant_new_bytestring_array((const char * const *) self->arguments, -1), '
      'g_variant_builder_end(&opts), g_variant_builder_end(&platform), exit_status)')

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
_rule('c.plugin.window', 'plugin',
      'The caller requests an extension set for window add-ins.',
      'Check the extension type for FLICKTERM_TYPE_WINDOW_ADDIN.',
      'This call does not identify which window extensions will run.',
      'peas_extension_set_new(engine, FLICKTERM_TYPE_WINDOW_ADDIN, NULL)')
_rule('c.plugin.application', 'plugin',
      'The caller requests an extension set for application add-ins.',
      'Check the extension type for FLICKTERM_TYPE_APP_ADDIN.',
      'This call does not identify which application extensions will run.',
      'peas_extension_set_new(engine, FLICKTERM_TYPE_APP_ADDIN, NULL)')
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
_rule('c.plugin.disable', 'plugin',
      'The caller asks Flickterm to disable the named module.',
      'Check that flick_plugins_set_enabled receives FALSE after app and module.',
      'The request can fail. It does not establish which module was selected.',
      'flick_plugins_set_enabled(app, module, FALSE)')
_rule('c.plugin.directory', 'plugin',
      'A window add-in receives the active directory field from the event.',
      'Check the third argument of the active-directory callback for event->addins->directory.',
      'The value may be absent. This call does not establish what an add-in does with it.',
      'flickterm_window_addin_active_directory_changed(addin, window, event->addins->directory)')
_rule('c.plugin.terminal', 'plugin',
      'A window add-in receives the terminal object when the active terminal changes.',
      'Check the active-terminal callback for the window and event->terminal arguments.',
      'Passing an object does not establish which data an add-in reads from it.',
      'flickterm_window_addin_active_terminal_changed(addin, window, event->terminal)')
_rule('c.credentials.token', 'credentials',
      'The askpass helper requests the named token field.',
      'Check the wide string argument of the variable lookup for MFATFM_ASKPASS_TOKEN.',
      'Only the field name is checked. The value, availability and use of that field remain unknown.',
      'variable(L"MFATFM_ASKPASS_TOKEN")')
_rule('c.credentials.prompt', 'credentials',
      'The askpass helper requests the SSH prompt field.',
      'Check the wide string argument of the variable lookup for SSH_ASKPASS_PROMPT.',
      'The prompt text and any response are outside this check.',
      'variable(L"SSH_ASKPASS_PROMPT")')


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


def facts(text: str, calls: list[dict], *, portable=False) -> dict:
    """Match whole call token sequences at the supplied physical coordinates."""
    symbols = _PATTERNS.keys() | {'fopen'} if portable else _PATTERNS
    wanted = {}
    for call in calls:
        symbol = call.get('symbol')
        if symbol not in symbols:
            continue
        if any(type(call.get(k)) is not int or call[k] < 1 for k in ('line', 'column', 'end')):
            continue
        if symbol == 'variable' and call.get('rule') != 'c.askpass':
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
        for fact_id, pattern, before, after in _PATTERNS[symbol]:
            stop = i + len(pattern)
            if (call.get('category') != FACTS[fact_id][0] or
                    i < len(before) or words[i-len(before):i] != before or
                    words[i:stop] != pattern or words[stop:stop+len(after)] != after or
                    bisect_right(lines, tokens[stop-1][1]) != call['end']):
                continue
            matches[key] = fact_id
            break
    return matches
