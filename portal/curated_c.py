"""Opt-in inventory for the historical Flickterm publisher."""

from . import c_inventory

_tokens = c_inventory._tokens

RULES = {**c_inventory.RULES, 'c.askpass': 'Reads a named request field in the Windows askpass helper.'}
EXTRA = {
    'flick_instance_forward': ('network', 'c.socket'),
    'flick_instance_listen': ('network', 'c.socket'),
    'flick_host_spawn': ('process', 'c.launch'),
    'flick_host_inspect': ('process', 'c.process.control'),
    'flick_host_terminate': ('process', 'c.process.control'),
    'flick_process_get_cwd': ('process', 'c.process.control'),
    'flick_process_foreground': ('process', 'c.process.control'),
    'flick_plugins_start': ('plugin', 'c.extension'),
    'flick_plugins_attach': ('plugin', 'c.extension'),
    'flick_plugins_rescan': ('plugin', 'c.extension'),
    'flick_plugins_set_enabled': ('plugin', 'c.extension'),
    'flick_plugins_guard_begin': ('plugin', 'c.extension'),
    'flick_plugins_guard_end': ('plugin', 'c.extension'),
    'flick_plugins_guard_reset': ('plugin', 'c.extension'),
    'flick_plugins_guard_tripped': ('plugin', 'c.extension'),
    'flick_plugin_host_install': ('plugin', 'c.extension'),
    'flickterm_window_addin_load': ('plugin', 'c.extension'),
    'flickterm_window_addin_unload': ('plugin', 'c.extension'),
    'flickterm_app_addin_load': ('plugin', 'c.extension'),
    'flickterm_app_addin_unload': ('plugin', 'c.extension'),
    'flickterm_app_addin_create_preferences': ('plugin', 'c.extension'),
    'flickterm_window_addin_terminal_added': ('plugin', 'c.extension'),
    'flickterm_window_addin_terminal_removed': ('plugin', 'c.extension'),
    'flickterm_window_addin_active_terminal_changed': ('plugin', 'c.extension'),
    'flickterm_window_addin_active_directory_changed': ('plugin', 'c.extension'),
    'flickterm_window_addin_tab_closed': ('plugin', 'c.extension'),
    'flick_diagnostics_events': ('logging', 'c.log'),
    'flick_diagnostics_start': ('logging', 'c.log'),
    'flick_application_notify': ('logging', 'c.notify'),
    'flick_profiles_load': ('config', 'c.settings'),
    'flick_profiles_save': ('config', 'c.settings'),
    'flick_shell_integration_apply': ('config', 'c.settings'),
    'flick_autostart_set': ('config', 'c.settings'),
    'flick_pane_send_input': ('terminal', 'c.pty'),
    'flick_pane_send_text': ('terminal', 'c.pty'),
}


def _extra(path, words, i):
    symbol = words[i]
    helper = path.rsplit('/', 1)[-1] == 'flickterm-askpass.c'
    askpass = (
        helper
        and symbol == 'variable'
        and words[i + 2] == 'L'
        and i + 3 < len(words)
        and words[i + 3]
        in {
            '"MFATFM_ASKPASS_TOKEN"',
            '"MFATFM_ASKPASS_CONTEXT"',
            '"MFATFM_ASKPASS_HINT"',
            '"SSH_ASKPASS_PROMPT"',
        }
    )
    return ('credentials', 'c.askpass') if askpass else EXTRA.get(symbol)


def scan(path, text):
    return c_inventory.scan(path, text, extension=_extra)
