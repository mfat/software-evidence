"""Optional exact historical C patterns."""

from . import c_facts
from .c_facts import _words

FACTS = dict(c_facts.FACTS)
_PATTERNS = {k: list(v) for k, v in c_facts._PATTERNS.items()}


def _rule(key, category, statement, check, limitation, *calls, before='', after=''):
    FACTS[key] = (category, statement, check, limitation)
    for call in calls:
        pattern = _words(call)
        _PATTERNS.setdefault(pattern[0], []).append((key, pattern, _words(before), _words(after)))


_rule(
    'c.launch.local',
    'process',
    'The terminal launcher receives a command, child environment, working directory and terminal dimensions.',
    'Compare the first three arguments with command, env and cwd, then check the column and row getters.',
    'The call does not establish which command runs or what the environment contains.',
    'gtk_ghostty_pty_spawn(command, (const char * const *) env, cwd, '
    'gtk_ghostty_terminal_get_columns(self->terminal), gtk_ghostty_terminal_get_rows(self->terminal), &error)',
)
_rule(
    'c.launch.host',
    'process',
    'The pane passes the command, terminal environment and saved working directory to the host launcher.',
    'Check that flick_host_spawn receives command, term_env and self->spawn_cwd before the terminal dimensions.',
    'The host may select a shell when no explicit command is supplied. This call does not establish success.',
    'flick_host_spawn(command, (const char * const *) term_env, self->spawn_cwd, '
    'gtk_ghostty_terminal_get_columns(self->terminal), gtk_ghostty_terminal_get_rows(self->terminal), &error)',
)
_rule(
    'c.launch.separate',
    'process',
    'The launcher requests a new process using the explicit --new-process argument.',
    'Look for program, the literal option and the terminating NULL in the spawn call.',
    'The executable path and whether the launch succeeds depend on earlier setup and the host.',
    'g_subprocess_launcher_spawn(launcher, &error, program, "--new-process", NULL)',
)
_rule(
    'c.process.folder',
    'process',
    'The host inspection asks for the working directory and omits the busy and program outputs.',
    'Check that flick_host_inspect receives two NULL output slots before the address of cwd.',
    'Whether the host returns a directory is outside this call.',
    'flick_host_inspect(pty, NULL, NULL, &cwd)',
)
_rule(
    'c.process.busy',
    'process',
    'The host inspection asks for busy status and passes a program output slot, omitting the working directory.',
    'Look for &busy, program and a final NULL in the call to flick_host_inspect.',
    'The program pointer may itself be null. The call cannot predict what the host reports.',
    'flick_host_inspect(pty, &busy, program, NULL)',
)
_rule(
    'c.bus.shell',
    'network',
    'The HostCommand request chooses the supplied argument vector when present, otherwise the fallback shell vector.',
    'Inspect the HostCommand method, the argv and argv[0] checks, the user_shell fallback and the two argument maps.',
    'The request does not establish which program the host starts or whether it accepts the request.',
    'g_dbus_connection_call_with_unix_fd_list_sync(connection, FLATPAK_BUS, FLATPAK_PATH, '
    'FLATPAK_IFACE, "HostCommand", g_variant_new("(^ay^aay@a{uh}@a{ss}u)", '
    'cwd != NULL ? cwd : g_get_home_dir(), argv != NULL && argv[0] != NULL ? argv : user_shell, '
    'g_variant_builder_end(&fd_map), g_variant_builder_end(&env_map), (guint32) WATCH_BUS), '
    'G_VARIANT_TYPE("(u)"), G_DBUS_CALL_FLAGS_NONE, -1, fds, NULL, NULL, error)',
)
_rule(
    'c.bus.inspect',
    'network',
    'A separate HostCommand request specifies the root directory as its working directory and an inspection timeout.',
    'Check the slash literal, argv, the file descriptor and environment maps, and INSPECT_TIMEOUT_MS.',
    'The timeout value and the contents of the argument vector are defined elsewhere.',
    'g_dbus_connection_call_with_unix_fd_list_sync(bus, FLATPAK_BUS, FLATPAK_PATH, '
    'FLATPAK_IFACE, "HostCommand", g_variant_new("(^ay^aay@a{uh}@a{ss}u)", "/", argv, '
    'g_variant_builder_end(&fd_map), g_variant_builder_end(&env_map), (guint32) WATCH_BUS), '
    'G_VARIANT_TYPE("(u)"), G_DBUS_CALL_FLAGS_NONE, INSPECT_TIMEOUT_MS, fds, NULL, NULL, NULL)',
)
_rule(
    'c.bus.hangup',
    'network',
    'The app asks the host to send SIGHUP to a process group through D-Bus.',
    'Check the HostCommandSignal method and the message fields pid, SIGHUP and TRUE.',
    'This request does not establish delivery or how the processes respond.',
    'g_dbus_connection_call(bus, FLATPAK_BUS, FLATPAK_PATH, FLATPAK_IFACE, "HostCommandSignal", '
    'g_variant_new("(uub)", pid, (guint32) SIGHUP, TRUE), NULL, G_DBUS_CALL_FLAGS_NONE, -1, NULL, NULL, NULL)',
)
_rule(
    'c.socket.dispatch',
    'network',
    'The listener receives the application ID and the application command-line handler.',
    'Look for g_application_get_application_id(app) and the flick_application_command_line callback.',
    'This registration does not establish that any request arrived or ran.',
    'flick_instance_listen(g_application_get_application_id(app), app, flick_application_command_line)',
)
_rule(
    'c.socket.forward',
    'network',
    'The forwarding request includes launch arguments, options, platform data and a place for the exit status.',
    'Check the argument array, both variant builders and the exit_status argument.',
    'The exact contents of the options and platform data require inspecting their construction.',
    'flick_instance_forward(g_application_get_application_id(G_APPLICATION(self)), '
    'g_variant_new_bytestring_array((const char * const *) self->arguments, -1), '
    'g_variant_builder_end(&opts), g_variant_builder_end(&platform), exit_status)',
)
_rule(
    'c.plugin.window',
    'plugin',
    'The caller requests an extension set for window add-ins.',
    'Check the extension type for FLICKTERM_TYPE_WINDOW_ADDIN.',
    'This call does not identify which window extensions will run.',
    'peas_extension_set_new(engine, FLICKTERM_TYPE_WINDOW_ADDIN, NULL)',
)
_rule(
    'c.plugin.application',
    'plugin',
    'The caller requests an extension set for application add-ins.',
    'Check the extension type for FLICKTERM_TYPE_APP_ADDIN.',
    'This call does not identify which application extensions will run.',
    'peas_extension_set_new(engine, FLICKTERM_TYPE_APP_ADDIN, NULL)',
)
_rule(
    'c.plugin.disable',
    'plugin',
    'The caller asks Flickterm to disable the named module.',
    'Check that flick_plugins_set_enabled receives FALSE after app and module.',
    'The request can fail. It does not establish which module was selected.',
    'flick_plugins_set_enabled(app, module, FALSE)',
)
_rule(
    'c.plugin.directory',
    'plugin',
    'A window add-in receives the active directory field from the event.',
    'Check the third argument of the active-directory callback for event->addins->directory.',
    'The value may be absent. This call does not establish what an add-in does with it.',
    'flickterm_window_addin_active_directory_changed(addin, window, event->addins->directory)',
)
_rule(
    'c.plugin.terminal',
    'plugin',
    'A window add-in receives the terminal object when the active terminal changes.',
    'Check the active-terminal callback for the window and event->terminal arguments.',
    'Passing an object does not establish which data an add-in reads from it.',
    'flickterm_window_addin_active_terminal_changed(addin, window, event->terminal)',
)
_rule(
    'c.credentials.token',
    'credentials',
    'The askpass helper requests the named token field.',
    'Check the wide string argument of the variable lookup for MFATFM_ASKPASS_TOKEN.',
    'Only the field name is checked. The value, availability and use of that field remain unknown.',
    'variable(L"MFATFM_ASKPASS_TOKEN")',
)
_rule(
    'c.credentials.prompt',
    'credentials',
    'The askpass helper requests the SSH prompt field.',
    'Check the wide string argument of the variable lookup for SSH_ASKPASS_PROMPT.',
    'The prompt text and any response are outside this check.',
    'variable(L"SSH_ASKPASS_PROMPT")',
)


def facts(text, calls):
    selected = [r for r in calls if r.get('symbol') != 'variable' or r.get('rule') == 'c.askpass']
    return c_facts.facts(text, selected, patterns=_PATTERNS, catalog=FACTS)
