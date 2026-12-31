"""Facts match selected inventory entries. The fixtures are never compiled."""
import unittest

from portal.curated_c_facts import FACTS, facts
from portal.curated_c import scan


class CFactTests(unittest.TestCase):
    def extract(self, body, path='src/sample.c'):
        text = 'void sample(void) {\n' + body + '\n}'
        calls = scan(path, text)
        return facts(text, calls)

    def test_plugin_loader_with_comments_and_wrong_languages(self):
        self.assertEqual(self.extract('  peas_engine_enable_loader (engine,\n /* lang */ "python");'),
                         {(2, 3, 'peas_engine_enable_loader'): 'c.plugin.python'})
        for arg in ('"lua"', 'language', '"python3"', '"python", NULL'):
            self.assertEqual(self.extract(f'peas_engine_enable_loader(engine,{arg});'), {})
        self.assertEqual(self.extract('/* peas_engine_enable_loader(engine, "python"); */'), {})

    def test_matching_site_never_labels_another_call_on_the_same_line(self):
        text = 'void watch(void) { kill(pid, SIGTERM); kill(pid, 0); }'
        calls = scan('src/diagnose.c', text)
        key = (1, text.rindex('kill')+1, 'kill')
        self.assertEqual(facts(text, calls), {key: 'c.process.probe'})
        self.assertEqual(facts(text, calls[:1]), {})
        for wrong in [dict(line=2), dict(end=3), dict(column=1), dict(symbol='fopen'),
                      dict(category='network'), dict(line=True)]:
            self.assertEqual(facts(text, [dict(calls[1], **wrong)]), {})

    def test_condition_roles_must_match(self):
        body = 'if (enabled ? peas_engine_load_plugin(engine, info) : peas_engine_unload_plugin(engine, info)) return;'
        self.assertEqual(list(self.extract(body).values()), ['c.plugin.load', 'c.plugin.unload'])
        for alternate in (body.replace('enabled', '!enabled'), body.replace('info', 'other', 1),
                          body.replace('enabled', 'disabled'), 'peas_engine_load_plugin(engine, info);'):
            self.assertEqual(self.extract(alternate), {})
        self.assertEqual(list(self.extract('flick_plugins_set_enabled(app, module, FALSE);').values()),
                         ['c.plugin.disable'])
        self.assertEqual(self.extract('flick_plugins_set_enabled(app, module, TRUE);'), {})

    def test_launch_parameters(self):
        local = '''gtk_ghostty_pty_spawn(command, (const char * const *) env, cwd,
                  gtk_ghostty_terminal_get_columns(self->terminal),
                  gtk_ghostty_terminal_get_rows(self->terminal), &error);'''
        self.assertEqual(self.extract(local), {(2, 1, 'gtk_ghostty_pty_spawn'): 'c.launch.local'})
        self.assertEqual(self.extract(local.replace('cwd,', 'NULL,')), {})
        separate = 'g_subprocess_launcher_spawn(launcher, &error, program, "--new-process", NULL);'
        self.assertEqual(list(self.extract(separate).values()), ['c.launch.separate'])
        self.assertEqual(self.extract(separate.replace('--new-process', '--other')), {})

    def test_dbus_must_match_method_signal_and_group(self):
        text = '''g_dbus_connection_call (bus, FLATPAK_BUS, FLATPAK_PATH, FLATPAK_IFACE, "HostCommandSignal",
            g_variant_new ("(uub)", pid, (guint32) SIGHUP, TRUE),
            NULL, G_DBUS_CALL_FLAGS_NONE, -1, NULL, NULL, NULL);'''
        self.assertEqual(list(self.extract(text).values()), ['c.bus.hangup'])
        for field in ('HostCommandSignal', 'SIGHUP', 'TRUE', 'FLATPAK_IFACE'):
            self.assertEqual(self.extract(text.replace(field, 'other')), {})

    def test_stream_and_connection_types(self):
        listener = '''g_socket_listener_add_address(G_SOCKET_LISTENER(service), address,
                    G_SOCKET_TYPE_STREAM, G_SOCKET_PROTOCOL_DEFAULT, NULL, NULL, &error);'''
        self.assertEqual(list(self.extract(listener).values()), ['c.socket.listen'])
        self.assertEqual(self.extract(listener.replace('STREAM', 'DATAGRAM')), {})
        self.assertEqual(list(self.extract('socket(AF_INET, SOCK_STREAM, 0);').values()), ['c.socket.ipv4'])
        self.assertEqual(self.extract('socket(AF_INET6, SOCK_STREAM, 0);'), {})

    def test_askpass_uses_only_recognized_named_fields(self):
        text = 'variable(L"MFATFM_ASKPASS_TOKEN"); variable(L"SSH_ASKPASS_PROMPT"); variable(L"OTHER");'
        result = self.extract(text, 'src/flickterm-askpass.c')
        self.assertEqual(list(result.values()), ['c.credentials.token', 'c.credentials.prompt'])
        self.assertEqual(self.extract(text, 'src/not-the-helper.c'), {})
        self.assertNotIn('OTHER', str(result))

    def test_fact_metadata(self):
        for key, (category, statement, check, limitation) in FACTS.items():
            self.assertTrue(key.startswith('c.'))
            self.assertIn(category, ('plugin', 'process', 'network', 'credentials'))
            self.assertTrue(all(v.strip() for v in (statement, check, limitation)))
