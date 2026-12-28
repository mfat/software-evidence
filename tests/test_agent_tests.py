"""Exercise only small source fragments. No imports from the applications."""
from copy import deepcopy
from unittest import TestCase

from portal import agent_queue, agent_tests
from portal.core import decode, encode


def context(source, symbol, at, language='python', decisions=(), end=None, column=None):
    lines = agent_queue.sanitized(source, language)
    end = end or at
    column = column or lines[at - 1].index(symbol) + 1
    return dict(record=dict(line=at, end=end, column=column, symbol=symbol, id='a'*64),
                filesha256='b'*64, language=language, function=[1, len(lines)],
                lines=[[i, line] for i, line in enumerate(lines, 1)],
                target=[at, end], decisions=list(decisions))


def results(ctx):
    return [agent_tests.exercise(ctx, opt['id']) for opt in agent_tests.options(ctx)]


class AgentSourceChecks(TestCase):
    def test_redacted_formatted_string_keeps_its_argument_position(self):
        ctx = context('mod = import_module(f".{hidden}", __name__)', 'import_module', 1)
        self.assertNotIn('hidden', str(ctx['lines']))
        checks = results(ctx)
        self.assertEqual(checks[-1]['property']['equals'], {'count': 2})
        self.assertTrue(any(x['property']['equals']=={'reference':'__name__'} for x in checks))
        self.assertFalse(any(x['property']['equals']=={'reference':'_'} for x in checks))

    def test_python_request_assignment_timeout_and_nearby_comparison(self):
        ctx = context('''req = urllib.request.Request(url, method=method, headers=headers)
with urllib.request.urlopen(req, timeout=15) as resp:
    body = resp.read() if method != "HEAD" else b""
''', 'urllib.request.urlopen', 2, decisions=[3])
        before = deepcopy(ctx)
        menu = agent_tests.options(ctx)
        self.assertEqual([x['id'] for x in menu], [1, 2, 3, 4, 5])
        assignment, condition, timeout, argument, arity = results(ctx)
        self.assertEqual(assignment['property']['equals'], {'name': 'req', 'call': 'urllib.request.Request'})
        self.assertEqual(assignment['control']['observed']['call'], 'urllib.request.alternate')
        self.assertEqual(condition['line'], 3)
        self.assertEqual(condition['property']['equals']['operator'], '!=')
        self.assertEqual(condition['control']['observed']['operator'], '==')
        self.assertEqual(timeout['property']['equals'], dict(keyword='timeout', positive_integer=True))
        self.assertEqual(timeout['control']['observed'], dict(keyword='timeout', positive_integer=False))
        self.assertEqual(timeout['control']['replacement'], '0')
        self.assertEqual(argument['property']['equals']['reference'], 'req')
        self.assertEqual(arity['property']['equals']['count'], 2)
        self.assertEqual(ctx, before)
        for item in results(ctx):
            self.assertEqual(item, decode(encode(item)))
            self.assertEqual(item, agent_tests.exercise(ctx, item['choice']))
            self.assertEqual(item['results'], {'original': 'pass', 'control': 'pass'})
            self.assertNotEqual(item['property']['equals'], item['control']['observed'])

    def test_c_window_uses_nested_call_and_actual_branch_operator(self):
        ctx = context('''if (g_str_equal (response, "website") && info != NULL)
  {
    g_autoptr (GtkUriLauncher) launcher = gtk_uri_launcher_new (peas_plugin_info_get_website (info));
    gtk_uri_launcher_launch (launcher, GTK_WINDOW (page->window), NULL, NULL, NULL);
  }
''', 'gtk_uri_launcher_launch', 4, 'c', [1])
        related, condition, nested, *_ = results(ctx)
        self.assertEqual(related['line'], 3)
        self.assertEqual(related['property']['equals']['nested_call'], 'peas_plugin_info_get_website')
        self.assertEqual(condition['property']['equals'], dict(left='info', operator='!=', right='NULL'))
        self.assertEqual(condition['control']['observed']['operator'], '==')
        self.assertEqual(nested['property']['position'], 2)
        self.assertEqual(nested['property']['equals'], dict(call='GTK_WINDOW', argument='page->window'))
        self.assertLessEqual(len(results(ctx)), 6)

    def test_select_the_correct_call_and_skip_literals_comments_and_redacted_names(self):
        source = '''/* if (fake != NULL) */ use (old); use (record->field, "fake, text", other (a, b));'''
        ctx = context(source, 'use', 1, 'c', [1], column=source.rindex('use') + 1)
        arg, member, arity = results(ctx)
        self.assertEqual(arg['property']['equals'], dict(call='other'))
        self.assertEqual(member['property']['equals'], dict(reference='record->field'))
        self.assertEqual(arity['property']['equals'], dict(count=3))
        self.assertEqual(arity['control']['observed'], dict(count=4))
        self.assertNotIn(b'fake', encode(results(ctx)))
        private = context('save("WITHHELD_VALUE", longname12345678, _)', 'save', 1)
        test, = results(private)
        self.assertEqual(test['property']['kind'], 'arity')
        self.assertNotIn(b'WITHHELD', encode(test))
        self.assertNotIn(b'longname', encode(test))

    def test_changed_argument_breaks_assignment_and_near_match_does_not_count(self):
        for source in ('request = build(url)\nopen_url(req)', 'obj.req = build(url)\nopen_url(req)',
                       'req = build(url) or fallback\nopen_url(req)', 'req = build(url)\nopen_url(req.other)'):
            ctx = context(source, 'open_url', 2)
            self.assertNotIn('assignment', [o['kind'] for o in agent_tests.options(ctx)])
        ctx = context('req = build(url)\nnext_step()\nopen_url(req)', 'open_url', 3)
        del ctx['lines'][1]
        self.assertNotIn('assignment', [o['kind'] for o in agent_tests.options(ctx)])
        ctx = context('if x != NULL:\n    send(req)', 'send', 2, decisions=[1])
        ctx['function'] = [2, 2]  # a reference outside the function
        self.assertNotIn('comparison', [o['kind'] for o in agent_tests.options(ctx)])

    def test_multiline_receiver_nested_delimiters_and_repeated_names(self):
        ctx = context('''store().send(
    obj.field,
    [one, two], {key: value, key2: value2},
    obj.field, flag=False,
)''', 'store().send', 1, end=5)
        flag, first, second, arity = results(ctx)
        self.assertEqual(flag['control']['replacement'], 'True')
        self.assertEqual(flag['line'], 4)
        self.assertEqual(first['property']['position'], 1)
        self.assertEqual(second['property']['position'], 4)
        self.assertEqual(arity['property']['equals'], {'count': 5})
        self.assertEqual(arity['control']['observed'], {'count': 6})

    def test_receiver_name_can_belong_to_a_button(self):
        ctx = context('''socket = Gtk.Button(label="button")
socket.connect("clicked", lambda _b: (hide(), show()))
''', 'socket.connect', 2)
        assign, arity = results(ctx)
        self.assertTrue(assign['property']['receiver'])
        self.assertEqual(assign['property']['equals'], dict(name='socket', call='Gtk.Button'))
        self.assertEqual(arity['property']['equals']['count'], 2)

    def test_dynamic_timeout_does_not_get_a_positive_integer_claim(self):
        for expr in ['variable', '15.0', '1 + 2', '-1', '0', '"15"', 'other(timeout=1)']:
            ctx = context('submit(timeout=' + expr + ')', 'submit', 1)
            self.assertTrue(all(not r['property']['equals'].get('positive_integer') for r in results(ctx)))

    def test_empty_call_and_invalid_selections(self):
        ctx = context('reset ();', 'reset', 1, 'c')
        test, = results(ctx)
        self.assertEqual(test['property']['equals'], {'count': 0})
        self.assertEqual(test['control']['observed'], {'count': 1})
        for choice in (True, False, '1', 0, 1.0, -1, 2, {}, None):
            with self.assertRaises(ValueError):
                agent_tests.exercise(ctx, choice)

    def test_truncation_and_unsupported_grammar_do_not_pass(self):
        ctx = context('start(item)', 'start', 1)
        for fragment in ['start(item', 'start([item)', 'start(lambda x, y: y)', 'start(x for x in y)']:
            ctx['lines'][0][1] = fragment
            self.assertEqual(agent_tests.options(ctx), [])
            with self.assertRaises(ValueError):
                agent_tests.exercise(ctx, 1)
        ctx = context('run(\n  arg\n)', 'run', 1, end=3)
        del ctx['lines'][1]
        with self.assertRaises(ValueError):
            agent_tests.options(ctx)
        ctx = context('start(argument);', 'start', 1, 'c')
        ctx['record']['symbol'] = 'other'
        self.assertEqual(agent_tests.options(ctx), [])

    def test_truth_check_toggles_only_a_complete_condition(self):
        for source, language, name, negative in [
                ('if (!paused)\n  reset ();', 'c', 'paused', True),
                ('if (done)\n  reset ();', 'c', 'done', False),
                ('reset()\nif not chunk:\n    return', 'python', 'chunk', True)]:
            ctx = context(source, 'reset', 2 if language == 'c' else 1, language,
                          [1 if language == 'c' else 2])
            test, arity = results(ctx)
            self.assertEqual(test['property']['equals'], dict(name=name, call=False, negated=negative))
            self.assertEqual(test['control']['observed'], dict(name=name, call=False, negated=not negative))
        ctx = context('if (!ready && enabled)\n  reset ();', 'reset', 2, 'c', [1])
        self.assertEqual([item['kind'] for item in agent_tests.options(ctx)], ['arity'])
        ctx = context('if (!ready ())', 'ready', 1, 'c', [1])
        test, arity = results(ctx)
        self.assertEqual(test['property']['equals'], dict(name='ready', call=True, negated=True))
        self.assertEqual(test['control']['replacement'], ' ')
