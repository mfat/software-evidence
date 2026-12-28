"""Direct, named C API calls in function bodies, for documentation coverage.

No compiler, build files, imports or macro expansion. Both sides of conditional
compilation may be present. Indirect calls, generated code, local wrappers and
identifiers shadowing a library function need separate inspection. A match is
a source location, not a prediction that the code runs or a file is accessed.
"""
from bisect import bisect_right
import re

RULES = {}
_CALLS = {}


def _register(rule, category, description, symbols):
    key = 'c.' + rule
    RULES[key] = description
    for symbol in symbols.split():
        _CALLS[symbol] = (category, key)


_register('file.read', 'file-read', 'Reads file contents, metadata, directory entries or an input stream.', '''
    read pread readv fread fgets getline getdelim fgetc fscanf readlink readlinkat
    stat fstat lstat access opendir readdir scandir _read ReadFile
    g_access g_stat g_lstat g_file_test g_file_get_contents g_file_read_link
    g_dir_open g_dir_read_name g_key_file_load_from_file g_mapped_file_new
    g_file_read g_file_read_async g_file_query_info g_file_query_info_async
    g_file_query_exists g_file_enumerate_children g_file_enumerate_children_async
    g_file_load_contents g_file_load_contents_async g_file_load_bytes g_file_load_bytes_async
    g_input_stream_read g_input_stream_read_async g_input_stream_read_bytes
    g_input_stream_read_bytes_async g_input_stream_read_all g_input_stream_read_all_async
''')
_register('file.write', 'file-write', 'Writes a stream or changes files, directories or permissions.', '''
    write writev pwrite fwrite fputs fputc fprintf vfprintf creat truncate ftruncate
    remove unlink unlinkat rmdir mkdir mkdirat rename chmod fchmod chown symlink link
    mkstemp _write _chsize WriteFile DeleteFileW MoveFileW CreateDirectoryW
    g_creat g_unlink g_remove g_rename g_chmod g_mkdir g_mkdir_with_parents
    g_mkstemp g_mkstemp_full g_file_open_tmp g_dir_make_tmp
    g_file_set_contents g_file_set_contents_full g_key_file_save_to_file
    g_file_replace_contents g_file_replace_contents_async g_file_replace_contents_bytes_async
    g_file_replace g_file_replace_async g_file_create g_file_create_async
    g_file_append_to g_file_copy g_file_copy_async g_file_move g_file_move_async
    g_file_delete g_file_delete_async g_file_trash g_file_make_directory
    g_file_make_directory_with_parents g_output_stream_write g_output_stream_write_async
    g_output_stream_write_all g_output_stream_write_all_async g_output_stream_write_bytes
''')
_register('open.read', 'file-read', 'Opens a file with an explicit read mode.', '')
_register('open.dynamic', 'file-open', 'Opens a file with unresolved access flags. Verify the access direction.', '')
_register('open.write', 'file-write', 'Opens a file with an explicit write, create or truncate mode.', '')
_register('socket', 'network', 'Uses a socket or network client, including local IPC and loopback.', '''
    socket connect listen bind accept accept4 send sendto sendmsg recv recvfrom recvmsg
    getaddrinfo gethostbyname g_socket_new g_socket_connect g_socket_listen
    g_socket_accept g_socket_bind g_socket_send g_socket_receive g_socket_send_to
    g_socket_receive_from g_socket_service_start g_socket_listener_add_address
    g_socket_listener_add_inet_port g_socket_client_connect g_socket_client_connect_async
    g_socket_client_connect_to_host g_socket_client_connect_to_host_async
    g_socket_client_connect_to_uri g_socket_client_connect_to_uri_async
    soup_session_send soup_session_send_async soup_session_send_and_read
    soup_session_send_and_read_async curl_easy_perform flick_instance_forward flick_instance_listen
''')
_register('bus', 'network', 'Exchanges messages over D-Bus, including local desktop services.', '''
    g_bus_get g_bus_get_sync g_dbus_connection_call g_dbus_connection_call_sync
    g_dbus_connection_call_with_unix_fd_list g_dbus_connection_call_with_unix_fd_list_sync
    g_dbus_proxy_call g_dbus_proxy_call_sync g_dbus_connection_emit_signal
''')
_register('launch', 'process', 'Starts a child process or asks a desktop service to launch an application.', '''
    system popen _popen fork vfork execl execle execlp execv execve execvp execvpe
    posix_spawn posix_spawnp CreateProcessA CreateProcessW ShellExecuteW
    g_spawn_async g_spawn_async_with_pipes g_spawn_async_with_pipes_and_fds
    g_spawn_async_with_fds g_spawn_sync g_spawn_command_line_async g_spawn_command_line_sync
    g_subprocess_new g_subprocess_newv g_subprocess_launcher_spawn g_subprocess_launcher_spawnv
    g_app_info_launch g_app_info_launch_default_for_uri g_app_info_launch_default_for_uri_async
    gtk_show_uri gtk_uri_launcher_launch gtk_file_launcher_launch
    gtk_ghostty_pty_spawn vte_terminal_spawn_async vte_terminal_spawn_sync
    vte_terminal_spawn_with_fds_async flick_host_spawn
''')
_register('process.control', 'process', 'Inspects process state or sends a signal to a process.', '''
    kill killpg g_subprocess_force_exit g_subprocess_send_signal TerminateProcess
    flick_host_inspect flick_host_terminate flick_process_get_cwd flick_process_foreground
''')
_register('secrets', 'credentials', 'Calls a credential prompt or password storage API.', '''
    getpass getpassphrase CredReadW CredWriteW CredDeleteW
    secret_password_store secret_password_store_sync secret_password_lookup
    secret_password_lookup_sync secret_password_clear secret_password_clear_sync
    secret_service_search secret_service_search_sync secret_item_get_secret
    g_mount_operation_set_password g_mount_operation_get_password
''')
_register('askpass', 'credentials', 'Reads a named request field in the Windows askpass helper.', '')
_register('extension', 'plugin', 'Configures, loads or dispatches to plugins or dynamic modules.', '''
    dlopen dlsym dlclose LoadLibraryW LoadLibraryA GetProcAddress g_module_open
    g_module_open_full g_module_symbol g_module_close peas_engine_enable_loader
    peas_engine_add_search_path peas_engine_prepend_search_path peas_engine_load_plugin
    peas_engine_unload_plugin peas_engine_rescan_plugins peas_engine_create_extension
    peas_extension_set_new peas_extension_set_foreach flick_plugins_start
    flick_plugins_attach flick_plugins_rescan flick_plugins_set_enabled
    flick_plugins_guard_begin flick_plugins_guard_end flick_plugins_guard_reset flick_plugins_guard_tripped
    flick_plugin_host_install flickterm_window_addin_load flickterm_window_addin_unload
    flickterm_app_addin_load flickterm_app_addin_unload flickterm_app_addin_create_preferences
    flickterm_window_addin_terminal_added flickterm_window_addin_terminal_removed
    flickterm_window_addin_active_terminal_changed flickterm_window_addin_active_directory_changed
    flickterm_window_addin_tab_closed
''')
_register('log', 'logging', 'Emits diagnostics or configures log handling.', '''
    g_log g_logv g_log_structured g_log_structured_standard g_debug g_info g_message
    g_warning g_critical g_error g_log_writer_default g_log_set_writer_func
    g_printerr perror syslog openlog flick_diagnostics_events flick_diagnostics_start
''')
_register('notify', 'logging', 'Builds or sends a user-visible desktop notification.', '''
    g_application_send_notification g_notification_new g_notification_set_body
    notify_notification_show flick_application_notify
''')
_register('clipboard', 'clipboard', 'Requests, copies or replaces clipboard data.', '''
    gdk_clipboard_read_async gdk_clipboard_read_text_async gdk_clipboard_read_texture_async
    gdk_clipboard_read_value_async gdk_clipboard_set_text gdk_clipboard_set_texture
    gdk_clipboard_set_content gdk_clipboard_set gdk_clipboard_set_value
    gtk_clipboard_set_text gtk_clipboard_request_text gtk_clipboard_wait_for_text
    gtk_ghostty_terminal_copy_clipboard gtk_ghostty_terminal_paste_clipboard
    vte_terminal_copy_clipboard vte_terminal_copy_clipboard_format
    vte_terminal_paste_clipboard vte_terminal_paste_primary GetClipboardData SetClipboardData
''')
_register('environment', 'config', 'Reads or updates process or child environment variables.', '''
    getenv _wgetenv setenv unsetenv putenv g_getenv g_setenv g_unsetenv
    g_environ_getenv g_environ_setenv g_environ_unsetenv g_subprocess_launcher_setenv
    g_subprocess_launcher_set_environ
''')
_register('settings', 'config', 'Reads, binds or changes app settings, profiles or shell integration.', '''
    g_settings_get g_settings_set g_settings_bind g_settings_bind_with_mapping
    g_settings_reset g_settings_get_user_value g_settings_apply g_settings_create_action
    flick_profiles_load flick_profiles_save flick_shell_integration_apply flick_autostart_set
''' + ' '.join(f'g_settings_{verb}_{kind}' for verb in ('get', 'set') for kind in
               'boolean double enum flags int int64 string strv uint uint64 value'.split()))
_register('pty', 'terminal', 'Opens a PTY or exchanges input, output or selections with a terminal.', '''
    openpty forkpty posix_openpt grantpt unlockpt tcsetattr
    gtk_ghostty_pty_open gtk_ghostty_pty_write gtk_ghostty_terminal_feed_data
    gtk_ghostty_terminal_paste_text gtk_ghostty_terminal_get_selected_text
    flick_pane_send_input flick_pane_send_text vte_terminal_feed vte_terminal_feed_child
    vte_terminal_paste_text vte_terminal_get_text vte_terminal_get_text_selected
''')

_OPEN = {'fopen', 'freopen', 'g_fopen', 'g_freopen', '_wfopen', 'fdopen',
         'open', 'openat', 'g_open', '_open', 'CreateFileA', 'CreateFileW'}
_WRITE_FLAGS = set('''O_WRONLY O_RDWR O_CREAT O_APPEND O_TRUNC _O_WRONLY _O_RDWR _O_CREAT
                      _O_APPEND _O_TRUNC GENERIC_WRITE GENERIC_ALL FILE_APPEND_DATA
                      FILE_WRITE_DATA CREATE_ALWAYS CREATE_NEW OPEN_ALWAYS TRUNCATE_EXISTING'''.split())

# Preserve physical offsets even across C line splices. Comments and literals
# are opaque so parentheses or braces inside them cannot affect navigation.
_SPLICE = re.compile(r'\\\r?\n')
_TOKEN = re.compile(
    r'//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|'
    r'"(?:[^"\\\n]|\\[^\n])*(?:"|(?=\n|\Z))|'
    r"'(?:[^'\\\n]|\\[^\n])*(?:'|(?=\n|\Z))|"
    r'\w+|->|[^\s]'
)


def _tokens(text):
    offsets = []
    removed = 0
    for splice in _SPLICE.finditer(text):
        offsets.append((splice.start() - removed, splice.end()))
        removed += len(splice[0])
    source = _SPLICE.sub('', text)
    skip_to = skipped = index = 0
    for t in _TOKEN.finditer(source):
        at, value = t.start(), t[0]
        if at < skip_to or value.startswith(('/*', '//')):
            continue
        if value == '#':
            end = source.find('\n', at)
            skip_to = len(source) if end == -1 else end
            continue
        while index < len(offsets) and offsets[index][0] <= at:
            start, end = offsets[index]
            skipped = end - start
            index += 1
        yield value, at + skipped


def _classify(words, start, stop):
    symbol = words[start]
    if symbol not in _OPEN:
        return _CALLS[symbol]
    # Only inspect top-level mode arguments. The path might be an expression.
    level = arg = 0
    writable = readable = False
    for i in range(start + 2, stop):
        token = words[i]
        if token in ('(', '[', '{'):
            level += 1
        elif token in (')', ']', '}'):
            level -= 1
        elif token == ',' and level == 0:
            arg += 1
        elif arg == (2 if symbol == 'openat' else 1) or (
                symbol.startswith('CreateFile') and arg == 4):
            if token in _WRITE_FLAGS or (token.startswith('"') and any(c in token for c in 'wa+')):
                writable = True
            elif token in {'O_RDONLY', '_O_RDONLY', 'GENERIC_READ', '"r"', '"rb"', '"rt"'}:
                readable = True
    if writable:
        return 'file-write', 'c.open.write'
    return ('file-read', 'c.open.read') if readable else ('file-open', 'c.open.dynamic')


def _scope(words, i, parens):
    while i >= 0 and words[i].startswith('G_GNUC_'):
        i -= 1
    while i in parens:
        name_at = parens[i] - 1
        if name_at < 0 or not words[name_at].isidentifier():
            break
        name = words[name_at]
        if name not in ('__attribute__', '__declspec') and not name.startswith('G_GNUC_'):
            return name
        i = name_at - 1
    return None


def scan(path: str, text: str) -> list[dict]:
    """Return source-ordered matches with one-based lines and character columns."""
    helper = path.rsplit('/', 1)[-1] == 'flickterm-askpass.c'
    tokens = list(_tokens(text))
    words = [t[0] for t in tokens]
    lines = [0] + [m.end() for m in re.finditer('\n', text)]
    stack, parens, ends = [], {}, {}
    for i, token in enumerate(words):
        if token == '(':
            stack.append(i)
        elif token == ')' and stack:
            opening = stack.pop()
            parens[i] = opening
            ends[opening] = i
    rows = []
    function = None
    depth = ignore_until = 0
    for i, symbol in enumerate(words):
        if symbol == '{':
            if depth == 0:
                function = _scope(words, i - 1, parens)
            depth += 1
        elif symbol == '}':
            depth = max(0, depth - 1)
            if depth == 0:
                function = None
        elif function and i > ignore_until and i + 1 in ends:
            if symbol in ('sizeof', '_Alignof', 'typeof', '__typeof__', '__alignof__'):
                ignore_until = ends[i + 1]
                continue
            askpass = (helper and symbol == 'variable' and words[i+2] == 'L' and
                       i + 3 < len(words) and words[i+3] in {
                           '"MFATFM_ASKPASS_TOKEN"', '"MFATFM_ASKPASS_CONTEXT"',
                           '"MFATFM_ASKPASS_HINT"', '"SSH_ASKPASS_PROMPT"'})
            if not askpass and symbol not in _CALLS and symbol not in _OPEN:
                continue
            prev = words[i - 1]
            if prev in ('.', '->') or (prev.isidentifier() and prev not in ('return', 'else', 'do')):
                continue
            if prev == '*' and i >= 2 and words[i-2] in ('FILE', 'void', 'char', 'GFile', 'gchar'):
                continue
            close = ends[i + 1]
            category, rule = ('credentials', 'c.askpass') if askpass else _classify(words, i, close)
            offset = tokens[i][1]
            line = bisect_right(lines, offset)
            rows.append(dict(line=line, end=bisect_right(lines, tokens[close][1]),
                             column=offset-lines[line-1]+1, symbol=symbol, category=category,
                             function=function, rule=rule))
    return rows
