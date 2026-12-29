"""Check the frozen questions and answer key. No target imports or path inference."""
import ast
from collections import Counter
from unittest import TestCase

from portal.core import BASE, encode, read, sha

ROOT = BASE / 'fixtures' / 'python-paths' / 'v1'
IDS = {f'{i:02}' for i in range(1, 13)}
FROZEN = '6f3cf3d31faa0d43e19f164d9adbd574bfcc983688fbe78ef7515a202eb52c65'


def cases(name):
    document = read(ROOT / f'{name}.json')
    if set(document) != {'schema', 'cases'} or document['schema'] != f'software-evidence/python-path-{name}/1':
        raise ValueError('Wrong Python path fixture format')
    return document['cases']


class PythonPathExamples(TestCase):
    def test_fixed_questions_and_three_distinct_outcomes(self):
        questions, answers = cases('queries'), cases('expected')
        self.assertEqual(set(questions), IDS)
        self.assertEqual(set(answers), IDS)
        self.assertEqual(Counter(a['result'] for a in answers.values()),
                         {'reaches': 4, 'does_not_reach': 4, 'unresolved': 4})
        for i in range(1, 13, 3):
            self.assertEqual({answers[f'{j:02}']['result'] for j in range(i, i + 3)},
                             {'reaches', 'does_not_reach', 'unresolved'})

    def test_questions_name_real_parameters_and_inventory_calls(self):
        from portal import projects, py_inventory

        for ident, query in cases('queries').items():
            with self.subTest(ident=ident):
                self.assertEqual(set(query), {'source', 'use', 'argument'})
                trees = modules(ident)
                self.assertGreaterEqual(len(trees), 2)
                for path in trees:
                    self.assertTrue(projects._include((ROOT / ident / path).relative_to(BASE).as_posix(), ['.']))
                self.assertNotEqual(query['source'][0], query['use'][0])
                self.assertIn(query['source'], [point for point, _ in nodes(trees, ast.arg)])
                path, line, column, symbol = query['use']
                inventory = py_inventory.scan(path, trees[path][0])
                self.assertIn((line, column, symbol), [(c['line'], c['column'], c['symbol']) for c in inventory])
                selected_argument(trees, query)

    def test_answer_citations_including_every_intermediate_step(self):
        questions = cases('queries')
        for ident, answer in cases('expected').items():
            with self.subTest(ident=ident):
                query = questions[ident]
                trees = modules(ident)
                self.assertEqual(set(answer), {'result', 'imports', 'path', 'reason', 'boundary'})
                imports = [p for p, _ in nodes(trees, (ast.Import, ast.ImportFrom)) if p[0] == query['source'][0]]
                self.assertTrue(imports)
                self.assertEqual(answer['imports'], imports)
                path = answer['path']
                if answer['result'] != 'reaches':
                    self.assertEqual(path, [])
                    reasons = {
                        'does_not_reach': {'reassigned', 'constant_return', 'different_function', 'different_argument'},
                        'unresolved': {'callback', 'conditional', 'dynamic_target', 'dynamic_index'},
                    }
                    self.assertIn(answer['reason'], reasons[answer['result']])
                    self.assertIn(answer['boundary'], [p for p, _ in nodes(trees, (ast.stmt, ast.expr))])
                    continue

                self.assertIsNone(answer['reason'])
                self.assertIsNone(answer['boundary'])
                self.assertEqual(path[0], ['parameter', *query['source']])
                self.assertEqual(path[-1], ['use', *selected_argument(trees, query)])
                allowed = {
                    'parameter': [p for p, _ in nodes(trees, ast.arg)],
                    'assign': [p for p, node in nodes(trees, ast.Name) if isinstance(node.ctx, ast.Store)],
                    'return': [p for p, _ in nodes(trees, ast.Return)],
                    'argument': [point(trees, p[0], arg) for p, call in nodes(trees, ast.Call) for arg in call.args],
                }
                self.assertIn('argument', [step[0] for step in path])
                for kind, *where in path[:-1]:
                    self.assertIn(where, allowed[kind])

    def test_v1_files_and_answer_key_are_frozen(self):
        # Pin the whole set, including unreferenced lookalikes and the scope document.
        files = {}
        for path in ROOT.rglob('*'):
            self.assertFalse(path.is_symlink(), path)
            if path.is_file():
                files[path.relative_to(ROOT).as_posix()] = sha(path.read_bytes())
        self.assertEqual(sha(encode(files)), FROZEN, 'Preserve v1 and add a new version for changed examples')


def modules(ident):
    root = ROOT / ident
    result = {}
    for path in sorted(root.rglob('*.py')):
        text = path.read_text(encoding='utf-8')
        name = path.relative_to(root).as_posix()
        result[name] = text, ast.parse(text, filename=name)
    return result


def point(trees, file, node):
    text = trees[file][0]
    line = text.splitlines()[node.lineno - 1]
    column = len(line.encode('utf-8')[:node.col_offset].decode('utf-8')) + 1
    return [file, node.lineno, column, ast.get_source_segment(text, node).splitlines()[0]]


def nodes(trees, kind):
    for file, (_, tree) in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, kind):
                yield point(trees, file, node), node


def selected_argument(trees, query):
    file = query['use'][0]
    call, = (node for location, node in nodes(trees, ast.Call)
             if location[0] == file and point(trees, file, node.func) == query['use'])
    index = query['argument']
    if type(index) is not int or not 0 <= index < len(call.args):
        raise ValueError('Invalid positional argument')
    return point(trees, file, call.args[index])
