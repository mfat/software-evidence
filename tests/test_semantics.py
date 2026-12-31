"""Small inert fixtures for dispatch, boundary and ambiguity checks."""

import unittest
from textwrap import dedent

from portal import review_bindings, review_scan, review_semantics


def scan(files, contracts=()):
    units, functions, events = [], [], []
    facts = {'entries': []}
    for path, text in files.items():
        text = dedent(text).strip()
        unit = review_scan._parse(path, text.encode())
        unit.lines = text.splitlines()
        units.append((unit, len(functions)))
        functions.extend(unit.functions)
    exports = review_bindings.exports(units, set(files), [])
    functions.clear()
    for unit, start in units:
        review_scan._link(functions, events, start, unit, exports)
    review_semantics.enrich(units, functions, events, facts, [], contracts)
    return {
        (f['name'], line, name): functions[idx]['name'] if idx is not None else None
        for f in functions
        for line, name, idx in f['calls']
    }, facts


class Semantics(unittest.TestCase):
    def test_import_and_attributes(self):
        calls, _ = scan(
            {
                'lib.py': """
            class Work:
                def __init__(self): pass
                def run(self): pass
            """,
                'app.py': """
            from lib import Work as Job
            class App:
                def setup(self):
                    self.job=Job()
                def start(self):
                    self.job.run()
                    a=Job()
                    a.run()
            def shadow(Job):
                a=Job()
                a.run()
            """,
            }
        )
        self.assertEqual(calls['App.setup', 4, 'Job'], 'Work.__init__')
        self.assertEqual(calls['App.start', 6, 'self.job.run'], 'Work.run')
        self.assertEqual(calls['App.start', 8, 'a.run'], 'Work.run')
        self.assertIsNone(calls['shadow', 10, 'Job'])
        self.assertIsNone(calls['shadow', 11, 'a.run'])

    def test_ambiguous_receiver(self):
        calls, facts = scan(
            {
                'a.py': """
            class A:
                def go(self): pass
            class B(A):
                def run(self):
                    self.x=A()
                    self.x=other()
                    self.x.go()
                    self.go()
                    super().go()
            class C(A,B):
                def run(self): self.go()
            """
            }
        )
        self.assertIsNone(calls['B.run', 7, 'self.x.go'])
        self.assertEqual(calls['B.run', 8, 'self.go'], 'A.go')
        self.assertIn('super', [rule for i, j, rule in facts['semantic']['edges']])
        self.assertIsNone(calls['C.run', 11, 'self.go'])

    def test_forward_and_dispatch(self):
        _, facts = scan(
            {
                'w.py': """
            def done(): pass
            def connect_widget(widget, fn):
                widget.connect('clicked',fn)
            def run(loop):
                connect_widget(done,done)
                loop.call_soon(done)
                loop.call_soon(missing)
            class Window(QDialog):
                def closeEvent(self,event): pass
            class Ordinary:
                def closeEvent(self,event): pass
            """
            }
        )
        self.assertCountEqual(
            [(e[0], e[3]) for e in facts['entries']],
            [
                ('forwarded callback', 'done'),
                ('scheduled callback', 'done'),
                ('framework override', 'Window.closeEvent'),
            ],
        )

    def test_external(self):
        _, facts = scan(
            {
                'app.py': """
            import os
            def read(): os.getcwd()
            def other(os): os.getcwd()
            """
            }
        )
        self.assertEqual(facts['semantic']['external'], [[0, 0]])

    def test_c(self):
        files = {
            'a.h': 'void run(void);',
            'a.c': '#include "a.h"\nvoid run(void) {}',
            'b.c': '#include "a.h"\nint main(void) { run(); }',
        }
        self.assertEqual(scan(files)[0]['main', 2, 'run'], 'run')
        self.assertIsNone(scan({**files, 'c.c': files['a.c']})[0]['main', 2, 'run'])
        self.assertIsNone(scan({**files, 'a.h': 'void other(void);'})[0]['main', 2, 'run'])
        files['a.c'] = '#include "a.h"\nstatic void run(void) {}'
        self.assertIsNone(scan(files)[0]['main', 2, 'run'])

    def test_contract(self):
        files = {
            'x.py': """
            def request(): send("open")
            class Server:
                def setup(self): self.handlers={"open": self.receive}
                def receive(self): pass
            """
        }
        spec = ['x.py', 'request', 1, 'x.py', 3, 'Server.receive', 'open']
        calls, facts = scan(files, [spec])
        self.assertEqual(len(facts['semantic']['ipc']), 1)
        self.assertIsNone(calls['request', 1, 'send'])
        with self.assertRaisesRegex(ValueError, 'IPC contract'):
            scan(files, [spec[:-1] + ['close']])

    def test_import_fallback_must_converge(self):
        code = """try:
    from .lib import Job
except ImportError:
    from pkg.lib import Job
def start(): Job()
"""
        files = {'pkg/lib.py': 'class Job:\n    def __init__(self): pass', 'pkg/app.py': code}
        self.assertEqual(scan(files)[0]['start', 5, 'Job'], 'Job.__init__')
        files['pkg/app.py'] = code.replace('pkg.lib', 'another.lib')
        self.assertIsNone(scan(files)[0]['start', 5, 'Job'])
        files['another/lib.py'] = files['pkg/lib.py']
        self.assertIsNone(scan(files)[0]['start', 5, 'Job'])

    def test_c_lifecycle_and_worker(self):
        _, facts = scan(
            {
                'main.c': """
            void start(void) {}
            void init(void) {
                app->activate = start;
                app->other = start;
                g_thread_new(name, start, data);
                g_idle_add(missing);
            }
            """
            }
        )
        self.assertCountEqual(
            [e[0] for e in facts['entries']], ['C lifecycle assignment', 'C scheduled callback']
        )

    def test_async_and_shadowed_callback(self):
        _, facts = scan(
            {
                'x.py': """
            import asyncio
            async def work(): pass
            def start(): asyncio.create_task(work())
            def other(work): asyncio.create_task(work())
            """
            }
        )
        self.assertEqual(len(facts['entries']), 1)
        self.assertEqual(facts['entries'][0][:4], ['scheduled callback', 'x.py', 3, 'work'])
