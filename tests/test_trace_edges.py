"""Exercise the Python path model on sources outside the frozen benchmark."""
from unittest import TestCase

from portal.py_paths import trace


READER = b'def fetch(part):\n    return open(part)\n'


def question():
    return dict(source=['orders.py', 2, 10, 'item'], use=['reader.py', 2, 12, 'open'], argument=0)


def sources(body='    fetch(item)'):
    return {'orders.py': ('from reader import fetch\ndef task(item):\n' + body + '\n').encode(),
            'reader.py': READER}


class TraceEdges(TestCase):
    def assert_inconclusive(self, files, query):
        try:
            answer = trace(files, query)
        except ValueError:
            return
        self.assertEqual(answer['result'], 'unresolved')
        self.assertEqual(answer['path'], [])
        self.assertTrue(answer['reason'])

    def test_package_alias_copy_and_character_columns(self):
        caller, callee = 'desk/ui/send.py', 'desk/ui/notice.py'
        files = {'desk/__init__.py': b'', 'desk/ui/__init__.py': b'',
                 caller: '''from .notice import publish as present
def submit(é, note):
    saved = note
    note = "other"
    present(é, saved)
'''.encode(),
                 callee: '''import logging
def publish(tag, msg):
    logging.info("café %s", msg)
'''.encode()}
        query = dict(source=[caller, 2, 15, 'note'], use=[callee, 3, 5, 'logging.info'], argument=1)
        result = trace(files, query)
        self.assertEqual(result['result'], 'reaches')
        self.assertEqual(result['path'], [
            ['parameter', caller, 2, 15, 'note'],
            ['assign', caller, 3, 5, 'saved'],
            ['argument', caller, 5, 16, 'saved'],
            ['parameter', callee, 2, 18, 'msg'],
            ['use', callee, 3, 29, 'msg'],
        ])
        self.assertEqual(trace(dict(reversed(list(files.items()))), query), result)

    def test_same_name_and_identical_source_in_different_modules(self):
        files = {'orders.py': b'''from reader import fetch as primary
from backup import fetch as secondary
def task(item):
    primary("spare")
    secondary(item)
''', 'reader.py': READER, 'backup.py': READER}
        query = dict(question(), source=['orders.py', 3, 10, 'item'])
        answer = trace(files, query)
        self.assertEqual(answer['result'], 'does_not_reach')
        self.assertEqual(answer['path'], [])
        alternate = trace(files, dict(query, use=['backup.py', 2, 12, 'open']))
        self.assertEqual(alternate['result'], 'reaches')
        self.assertEqual(alternate['path'][-1], ['use', 'backup.py', 2, 17, 'part'])

    def test_shadowed_import_and_unsupported_calls(self):
        files = sources()
        files['orders.py'] = b'from reader import fetch\ndef task(item, fetch):\n    fetch(item)\n'
        self.assert_inconclusive(files, question())
        for body in ('    task(item)\n    fetch(item)', '    fetch(item.lower())',
                     '    fetch(part=item)', '    fetch(*item)', '    fetch = item\n    fetch(item)'):
            with self.subTest(body=body):
                self.assert_inconclusive(sources(body), question())

    def test_absent_or_invalid_source_never_gives_a_negative(self):
        for filename in ('orders.py', 'reader.py'):
            for raw in (None, b'def broken(:', b'\xff'):
                files = sources()
                del files[filename]
                if raw is not None:
                    files[filename] = raw
                with self.subTest(file=filename, raw=raw):
                    self.assert_inconclusive(files, question())
        files = sources()
        files['orders.py'] = b'from bridge import route\ndef task(item):\n    route(item)\n'
        self.assert_inconclusive(files, question())

    def test_bad_question_never_silently_selects_a_nearby_argument(self):
        for change in (dict(argument=-1), dict(argument=False), dict(argument=1),
                       dict(use=['reader.py', 2, 13, 'open']), dict(use=['reader.py', 2, 12, 'load']),
                       dict(source=['orders.py', 2, 10, 'other'])):
            with self.subTest(change=change):
                self.assert_inconclusive(sources(), dict(question(), **change))
