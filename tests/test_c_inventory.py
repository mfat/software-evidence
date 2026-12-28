"""Small C source fixtures. No compiler, file I/O, target loading or network."""
import unittest
from portal.c_inventory import RULES, scan


class CInventoryTests(unittest.TestCase):
    def collect(self, text, path='src/sample.c'):
        rows = scan(path, text)
        for row in rows:
            self.assertEqual(set(row), {'line', 'end', 'column', 'symbol', 'category', 'function', 'rule'})
            self.assertIn(row['rule'], RULES)
            self.assertGreaterEqual(row['line'], 1)
            self.assertGreaterEqual(row['column'], 1)
            self.assertGreaterEqual(row['end'], row['line'])
        return rows

    def test_multiline_and_nested_gtk_calls(self):
        code = """static void
copy_report (Widget *dialog)
{
  gdk_clipboard_set_text (
    gtk_widget_get_clipboard (dialog),
    g_getenv ("LANG"));
}
"""
        result = self.collect(code)
        self.assertEqual(result[0], dict(line=4, end=6, column=3, symbol='gdk_clipboard_set_text',
                                         category='clipboard', function='copy_report', rule='c.clipboard'))
        self.assertEqual((result[1]['line'], result[1]['column'], result[1]['symbol']),
                         (6, 5, 'g_getenv'))
        self.assertEqual(self.collect(code), result)

    def test_skip_non_calls_and_declarations(self):
        code = r'''
#define OUTPUT(x) g_debug(x) \
    + system("skipped")
extern int system(const char *cmd);
extern int (*ptr)(int);
int read(int fd, void *buf, int len) {
    extern int write(int, char *, int);
    extern FILE *fopen(const char*, const char*);
    // open("foo", 0);
    /* g_file_set_contents (} ); */
    const char *s = "quoted \" g_debug() { \"";
    char c = '}';
    (void) sizeof (system("hi"));
    ptr->write("x");
    obj.open("x");
    void *callback = G_CALLBACK (g_debug);
    if (0) { g_debug /* opaque */ ("ok"); }
    return 0;
}
'''
        self.assertEqual([(r['symbol'], r['function']) for r in self.collect(code)],
                         [('g_debug', 'read')])

    def test_native_file_modes(self):
        code = '''int test(void) {
            FILE *one = g_fopen("a", "rb");
            FILE *two = fopen(path(1, 2), "r+");
            int three = g_open(path, O_CREAT | O_RDWR, 0600);
            int four = openat(base, name, O_RDONLY);
            HANDLE five = CreateFileW(p, GENERIC_WRITE, 0, NULL, OPEN_ALWAYS, 0, NULL);
            return open(path, flags);
        }'''
        self.assertEqual([r['category'] for r in self.collect(code)],
                         ['file-read','file-write','file-write','file-read','file-write','file-read'])

    def test_direct_network_process_plugin_and_terminal_calls(self):
        code = '''static void connect_guest(void) {
          if (active) { g_socket_client_connect(c, target, NULL, NULL); }
          if (flag ? peas_engine_load_plugin(engine, info) : peas_engine_unload_plugin(engine, info)) {
              gtk_ghostty_pty_spawn(pty, args);
          }
        }
        static void paste(void) {
            vte_terminal_feed_child(term, data, n); g_debug("done"); g_debug("again");
        }'''
        rows = self.collect(code)
        self.assertEqual([r['category'] for r in rows],
                         ['network','plugin','plugin','process','terminal','logging','logging'])
        self.assertEqual([r['function'] for r in rows], ['connect_guest'] * 4 + ['paste'] * 3)
        self.assertLess(rows[-2]['column'], rows[-1]['column'])

    def test_line_splices_keep_coordinates_and_skip_comments(self):
        source = 'void on_event(void) {\n// example \\\n write(fd, ptr, 0);\n g_deb\\\nug("one");\n g_debug("two");\n}\n'
        rows = self.collect(source.replace('\n','\r\n'))
        self.assertEqual([(r['line'], r['column'], r['end']) for r in rows], [(4,2,5),(6,2,6)])

    def test_conditional_branches_do_not_imply_runtime_execution(self):
        code = '''int transfer(void) {
#ifdef G_OS_WIN32
            return WriteFile(out, data, len, NULL, NULL);
#else
            return write(out, data, len);
#endif
        }'''
        self.assertEqual([r['symbol'] for r in self.collect(code)], ['WriteFile','write'])

    def test_credential_and_named_askpass_calls(self):
        source = '''int read_input(void) {
          variable(L"MFATFM_ASKPASS_TOKEN");
          variable(L"MFATFM_ASKPASS_PORT");
          secret_password_lookup_sync(schema, NULL, NULL);
        }'''
        self.assertEqual([r['symbol'] for r in self.collect(source)], ['secret_password_lookup_sync'])
        rows = self.collect(source, 'src/flickterm-askpass.c')
        self.assertEqual([r['rule'] for r in rows], ['c.askpass', 'c.secrets'])

    def test_no_invented_spans_for_unbalanced_call(self):
        self.assertEqual(self.collect('void f() { g_warning("incomplete"; }'), [])
