from importlib.util import find_spec
from unittest import TestCase, skipUnless
from unittest.mock import patch

from portal import core, project_scan, review_ecma, review_scan, review_scope
from tests import test_project_cli

PARSERS = all(find_spec(p) for p in ('tree_sitter', 'tree_sitter_javascript', 'tree_sitter_typescript'))


class Independent(TestCase):
    setUp = test_project_cli.Portable.setUp
    git = test_project_cli.Portable.git
    cli = test_project_cli.Portable.cli

    def build(self, files):
        for p, s in files.items():
            dest = self.clone / p
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_text(s)
        self.git('add', '.')
        self.git('commit', '-qm', 'fresh')
        self.git('tag', 'v3')
        self.add[self.add.index('v2')] = 'v3'
        self.cli(*self.add, '--out', self.site)
        self.cli(
            'check',
            '--registry',
            self.registry,
            '--site',
            self.site,
            '--replay',
            '--git',
            'example-client=' + str(self.clone),
        )
        self.assertNotIn('UNPUBLISHED', self.report.read_text())
        return core.read(self.report)['review']

    def test_exports_dispatch_and_loops(self):
        r = self.build(
            {
                'pkg/__init__.py': 'from .worker import store, Worker\n__all__=["store","Worker"]',
                'pkg/worker.py': """import asyncio as aio
class Root:
 def fire(self): open('x')
class A(Root): pass
class B(Root):
 def fire(self): open('y')
class Worker(A,B):
 def apply(self):
  getattr(self,'fire')()
  getattr(self,unknown)()
class Conn(aio.Protocol):
 def data_received(self,data): store()
def store():
 Worker().apply()
def tick(): store()
def setup():
 loop=aio.get_running_loop()
 loop.add_reader(2,tick)
def nope(loop): loop.add_reader(2,store)
""",
            }
        )
        g = r['graph']
        self.assertTrue(
            {'public API', 'server handler', 'scheduled callback'} <= {e[0] for e in g['entries']}
        )
        self.assertEqual([e[3] for e in g['entries'] if e[0] == 'scheduled callback'], ['tick'])
        self.assertIn('store', [e[3] for e in g['entries'] if e[0] == 'public API'])
        calls = {f['name']: f['calls'] for f in r['functions']}
        self.assertEqual(
            [r['functions'][i]['name'] for _, _, i in calls['Worker.apply'] if i is not None],
            ['B.fire'],
        )
        self.assertEqual(r['functions'][calls['store'][0][2]]['name'], 'Worker.apply')

    def test_c(self):
        g = self.build(
            {
                'lib.h': 'int send_data(void);\nstatic int hidden(void);',
                'lib.c': """#include "lib.h"
int send_data(void) { return write(1,b,n); }
static int hidden(void) { return 0; }
static void tick(void) { send_data(); }
void install(void) { uv_listen(get(a,b), 10, tick); }
""",
            }
        )['graph']
        self.assertEqual(
            {(e[0], e[3]) for e in g['entries'] if e[1] == 'lib.c'},
            {('C header API', 'send_data'), ('C event callback', 'tick')},
        )

    @skipUnless(PARSERS, 'optional Tree-sitter grammars')
    def test_ecma(self):
        g = self.build(
            {
                'lib.js': """const fs=require("fs")
const u={x(){}},v={x(){}}
module.exports=save
function save(){fs.writeFileSync('UNPUBLISHED','x')}
""",
                'vendor/web.ts': """import {readFileSync as read} from "node:fs"
export class Reader { get(){ return this.load() } private load(){return read("UNPUBLISHED")} }
""",
            }
        )['graph']
        self.assertTrue({'Reader.get', 'save'} <= {e[3] for e in g['entries']})
        self.assertNotIn('Reader.load', [e[3] for e in g['entries']])
        self.assertTrue(
            all(g['reverse'][k] for k, e in enumerate(g['effects']) if e[1].endswith(('.js', '.ts')))
        )
        self.assertEqual(g['scope']['counts']['dependency candidate'], [1, 1])
        self.assertFalse(any(g['effects'][k][1].startswith('vendor/') for _, k in g['scope']['first']))

    @skipUnless(PARSERS, 'optional Tree-sitter grammars')
    def test_shadow(self):
        for code in (
            'function f(fs){fs.readFile(x)}',
            'const fs=require("other");fs.readFile(x)',
            'import fs from "fs"; function f(fs){fs.readFile(x)}',
        ):
            self.assertEqual(review_ecma.scan('web.js', code), [])
        self.assertIsNone(review_scan._parse('a.ts', b'export class { bad ('))

    def test_unavailable(self):
        f = {'path': 'a.js', 'language': 'javascript'}
        with patch.dict('sys.modules', {'tree_sitter': None}):
            self.assertEqual(project_scan._parse(None, None, f, b'x()'), [])
        self.assertEqual(f['skip'], 'Tree-sitter unavailable')

    def test_scope(self):
        self.assertEqual(review_scope.classify('src/fixtures/a.js'), 'test')
        self.assertEqual(review_scope.classify('example/a.c'), 'example')
        self.assertEqual(review_scope.classify('tools/a.py'), 'utility')
        self.assertEqual(review_scope.classify('src/vendorized.py'), review_scope.FIRST)


class Evaluation(TestCase):
    def test_protocol(self):
        from pathlib import Path

        from tools.flow_benchmark import aggregate, metrics

        root = Path(__file__).resolve().parents[1]
        path = root / 'data/phase12'
        labels = core.read(path / 'labels.json')
        audit = core.read(path / 'audit.json')
        after = core.read(root / 'evidence/phase12-hold.json')
        self.assertEqual(aggregate(after, audit)['audited']['total'], 24)
        self.assertEqual(set(labels), set(after))
        self.assertEqual(set(labels), set(audit))
        for name, r in after.items():
            self.assertEqual(r['generator'], (path / 'generator.sha256').read_text().strip())
            self.assertEqual(r['commit'], labels[name]['commit'])
            self.assertEqual(len(labels[name]['pairs']), len(r['results']))
            self.assertEqual([s[3] for s in r['sample']], [a[0] for a in audit[name]['reviews']])
            self.assertEqual(
                r['metrics'],
                metrics(
                    {code: sum(x[0] == code for x in r['results']) for code in ('TP', 'FP', 'FN', 'TN')}
                ),
            )

    def test_scoring(self):
        from tools.flow_benchmark import score

        g = {
            'entries': [['root', 'a.py', 1, 'main', 0]],
            'effects': [['id', 'a.py', 2, 'io.open']],
            'reverse': [[0]],
        }
        r = {
            'release': {'commit': 'a'},
            'review': {'functions': [{'path': 'a.py', 'line': 1, 'name': 'main'}], 'graph': g},
        }
        pair = ['a.py', 1, 'main', 'a.py', 2, 'open']
        labels = {'commit': 'a', 'pairs': [[*pair, True], ['a.py', 1, 'main', 'a.py', 3, 'open', True]]}
        self.assertEqual(score(r, labels)['metrics']['recall'], 0.5)
        labels['pairs'][0][-1] = False
        self.assertEqual(score(r, labels)['metrics']['FP'], 1)
        g['effects'] *= 2
        self.assertIsNone(score(r, labels)['metrics']['precision'])
        labels['pairs'].append([*pair, True])
        with self.assertRaises(ValueError):
            score(r, labels)
        with self.assertRaises(ValueError):
            score(r, dict(labels, commit='b'))
