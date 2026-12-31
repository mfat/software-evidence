"""Regression cases for review/5 dispatch and gap reasons."""

import unittest
from textwrap import dedent

from portal import review_gaps, review_scan, review_semantics
from tests.test_semantics import scan


def read_source(text):
    text = dedent(text).strip()
    unit = review_scan._parse('app.py', text.encode())
    unit.lines = text.splitlines()
    fns, events = [], []
    review_scan._link(fns, events, 0, unit)
    review_semantics.enrich([(unit, 0)], fns, events, {'entries': []}, [], [])
    return unit, events


class Dispatch(unittest.TestCase):
    def test_graph_boundaries(self):
        names = ['start', 'called', 'isolated', 'emit', 'receiver', 'helper', 'other']
        functions = [{'name': name, 'calls': []} for name in names]
        functions[0]['calls'] = [[2, 'called', 1], [3, 'obj.helper', None], [4, 'sys.other', None]]
        functions[2]['calls'] = [[9, 'emit', 3]]
        reasons = review_gaps.classify(
            functions,
            [{'callback': 'obj.receiver', 'target': None}],
            [[0]],
            [[None] * 5 + [o] for o in [*range(7), None]],
            [[0]] + [[]] * 7,
            [[0, 2]],
        )
        self.assertEqual(
            reasons,
            [
                'attributed',
                'analysis limit',
                'no indexed caller or name match',
                'disconnected caller chain',
                'unresolved callback name match',
                'unresolved call name match',
                'no indexed caller or name match',
                'no unique call owner',
            ],
        )

    def test_dispatch_requires_call(self):
        body = """class Router:
    def setup(self): self.routes={'private':self.work}
    def work(self): pass
    def dispatch(self,key):
        callback=self.routes.get(key)
        return callback()
"""
        _, facts = scan({'router.py': body})
        self.assertEqual(facts['entries'], [['dispatch table', 'router.py', 2, 'Router.work', 1]])
        for alt in [
            body.replace('callback()', 'callback'),
            body.replace('get(key)', 'get("private")'),
            body.replace('callback()', 'other()'),
            body.replace('self.work}', "self.work,'private':self.work}"),
        ]:
            self.assertFalse(scan({'router.py': alt})[1]['entries'])

    def test_parameter_forwarding(self):
        body = """def wire(window):
    button.connect("response", window.send)
    window.send()
def wrap(w): wire(w)
class A:
    def start(self): wrap(self)
    def send(self): pass
"""
        unit, events = read_source(body)
        self.assertEqual(unit.functions[events[0]['target']]['name'], 'A.send')
        self.assertEqual(unit.functions[0]['calls'][-1][-1], events[0]['target'])
        for alt in [
            body + body[body.index('class A') :].replace('class A', 'class B'),
            body.replace('    button', '    window=other\n    button'),
            body + 'def other(w): wrap(w)',
        ]:
            unit, events = read_source(alt)
            self.assertIsNone(events[0]['target'])
            self.assertIsNone(unit.functions[0]['calls'][-1][-1])

    def test_annotations_and_imports(self):
        files = {
            'pkg/lib.py': """class Client:
    def request(self): pass
def load(): pass
""",
            'pkg/app.py': """try:
    from .lib import Client,load
except ImportError:
    from pkg.lib import Client,load
class App:
    def __init__(self,client:Client): self.client=client
    def go(self): self.client.request()
def start(): load()
def shadow(load): load()
""",
        }
        calls, _ = scan(files)
        self.assertEqual(calls['App.go', 7, 'self.client.request'], 'Client.request')
        self.assertEqual(calls['start', 8, 'load'], 'load')
        self.assertIsNone(calls['shadow', 9, 'load'])

    def test_signals_and_main(self):
        unit, events = read_source("""
            def start(): pass
            def setup():
                widget.connect('notify::private-data',start)
                db.connect('not-a-signal',start)
            if __name__=='__main__': raise SystemExit(start())
        """)
        self.assertEqual([e['signal'] for e in events], ['notify::property'])
        self.assertEqual(unit.entries, [['main guard', 'app.py', 5, 'start', 0]])

    def test_registration_requires_action_table_use(self):
        body = """void go(void) {}
static const GActionEntry items[] = { { .name = "open", .activate = go } };
void setup(void) { g_action_map_add_action_entries(G_ACTION_MAP(app), items, 1, data); }
"""
        self.assertEqual(
            scan({'a.c': body})[1]['entries'], [['GAction registration', 'a.c', 2, 'go', 0]]
        )
        self.assertFalse(scan({'a.c': body.replace(', items,', ', other,')})[1]['entries'])
