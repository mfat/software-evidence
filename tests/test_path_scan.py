"""Run the 2A questions against source bytes alone, then open the separate answer key."""
from unittest import TestCase

from portal import py_paths
from tests.test_python_paths import ROOT, cases


class PathScan(TestCase):
    def test_exact_frozen_answers(self):
        observations = {}
        for ident, query in cases('queries').items():
            root = ROOT / ident
            files = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*.py')}
            observations[ident] = py_paths.trace(files, query)
        expected = cases('expected')
        self.assertEqual(observations.keys(), expected.keys())
        for ident, answer in observations.items():
            with self.subTest(ident=ident):
                self.assertEqual(answer, expected[ident])


class ImportScope(TestCase):
    def test_only_the_explicit_submodule_can_receive_the_parameter(self):
        files = {'pkg/__init__.py': b'', 'pkg/other.py': b'def show(item): pass\n',
                 'pkg/view.py': b'def show(item): open(item)\n'}
        for names, verdict in [('import pkg', 'unresolved'), ('import pkg.other', 'unresolved'),
                               ('import pkg.view, pkg.other', 'reaches'),
                               ('from pkg import view as panel', 'reaches')]:
            with self.subTest(imports=names):
                target = 'panel' if names.startswith('from') else 'pkg.view'
                files['caller.py'] = f'{names}\ndef start(item): {target}.show(item)\n'.encode()
                query = dict(source=['caller.py', 2, 11, 'item'],
                             use=['pkg/view.py', 1, 17, 'open'], argument=0)
                self.assertEqual(py_paths.trace(files, query)['result'], verdict)

    def test_two_calls_to_the_same_helper_are_not_two_different_functions(self):
        files = {'caller.py': b'from util import prep\ndef start(item):\n    prep(item)\n    open(prep("other"))\n',
                 'util.py': b'def prep(text): return text\n'}
        query = dict(source=['caller.py', 2, 11, 'item'], use=['caller.py', 4, 5, 'open'], argument=0)
        result = py_paths.trace(files, query)
        self.assertEqual(result['result'], 'does_not_reach')
        self.assertNotEqual(result['reason'], 'different_function')

    def test_repeated_target_cannot_be_decided_by_first_call(self):
        files = {'caller.py': b'from util import send\ndef start(item):\n    send("other")\n    send(item)\n',
                 'util.py': b'def send(text): open(text)\n'}
        query = dict(source=['caller.py', 2, 11, 'item'], use=['util.py', 1, 17, 'open'], argument=0)
        result = py_paths.trace(files, query)
        self.assertEqual((result['result'], result['path'], result['reason']), ('unresolved', [], 'multiple_visits'))

    def test_rebound_package_name_and_local_import_after_return(self):
        files = {'pkg/__init__.py': b'', 'pkg/view.py': b'def show(item): open(item)\n',
                 'other.py': b'', 'caller.py': b'import pkg.view, other as pkg\ndef start(item): pkg.view.show(item)\n'}
        query = dict(source=['caller.py', 2, 11, 'item'], use=['pkg/view.py', 1, 17, 'open'], argument=0)
        with self.assertRaises(ValueError):
            py_paths.trace(files, query)
        for stmt in ('import other as show', 'yield item'):
            files['caller.py'] = ('from pkg.view import show\ndef start(item):\n'
                                  '    return show(item)\n    ' + stmt + '\n').encode()
            self.assertEqual(py_paths.trace(files, query)['result'], 'unresolved')

    def test_unmodeled_behavior_stops_without_running_code(self):
        files = {'client.py': b'from files import get\ndef run(key): get(key)\n',
                 'files.py': b'raise RuntimeError("must not execute")\ndef get(key): open(key)\n'}
        query = dict(source=['client.py', 2, 9, 'key'], use=['files.py', 2, 15, 'open'], argument=0)
        with self.assertRaisesRegex(ValueError, 'module-level'):
            py_paths.trace(files, query)
