"""Cross-module operands in regular packages, without importing the target."""
from unittest import TestCase

from portal import py_paths


class RealShapes(TestCase):
    def test_annotated_names_and_no_rebinding_guard(self):
        files = {
            'pkg/__init__.py': b'from .boot import setup\nsetup()\n',
            'pkg/start.py': b"""from pkg.finish import move
STATE = "other"
class Settings: pass
def complete(output: str):
    move("temp", output)
""",
            'pkg/finish.py': b"""import os
def move(left, right):
    if os.path.exists(right):
        try:
            os.chmod(right, 384)
        except OSError:
            pass
    os.replace(left, right)
"""}
        query = dict(source=['pkg/start.py', 4, 14, 'output: str'],
                     use=['pkg/finish.py', 8, 5, 'os.replace'], argument=1)
        result = py_paths.trace(files, query)
        self.assertEqual(result['result'], 'reaches')
        self.assertEqual(result['path'][-1], ['use','pkg/finish.py',8,22,'right'])
        for change in (b'right = "other"', b'unknown(right)', b'return', b'os.replace(left, right)'):
            with self.subTest(change=change):
                changed = dict(files)
                changed['pkg/finish.py'] = files['pkg/finish.py'].replace(b'os.chmod(right, 384)', change)
                self.assertEqual(py_paths.trace(changed, query)['result'], 'unresolved')

    def test_lexical_wrapper_stops_before_the_parser_result(self):
        files = {
            'main.py': b"""from codec import detect as check
def run(address):
    try:
        return check(address)
    except ValueError:
        return False
""",
            'codec.py': b"""from urllib.parse import urlsplit as split
def detect(value):
    return split(value).path.endswith("example")
"""}
        query = dict(source=['main.py', 2, 9, 'address'],
                     use=['codec.py', 3, 12, 'split'], argument=0)
        self.assertEqual(py_paths.trace(files, query)['result'], 'reaches')
        for extra in ({'urllib.py': b''}, {'urllib/__init__.py': b''},
                      {'main.py':files['main.py'].replace(b'return False',b'return check("new")')},
                      {'codec.py':files['codec.py'].replace(b'split(value)',b'split(value.strip())')}):
            with self.subTest(files=list(extra)):
                self.assertEqual(py_paths.trace({**files, **extra}, query)['result'], 'unresolved')
