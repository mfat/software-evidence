import json
from importlib.util import find_spec
from unittest import TestCase, skipUnless

from portal import core, review_scan, review_typescript
from tests import test_phase12, test_phase13
from tools import clang_calls

COMPILER = (
    test_phase12.PARSERS
    and (review_typescript.BASE / 'node_modules/typescript/lib/typescript.js').exists()
)


class Portable(TestCase):
    setUp = test_phase12.Independent.setUp
    git = test_phase12.Independent.git
    cli = test_phase12.Independent.cli
    build = test_phase12.Independent.build

    def test_registries(self):
        r = self.build(
            {
                'callbacks.py': """from asyncio import Protocol as Base
class Parent(Base): pass
class Site(Parent):
 def data_received(self,data): open('x')
 def setup(self):
  self.table={k:getattr(self,k) for k in dir(self) if k.startswith('do_')}
  self.unused={k:getattr(self,k) for k in dir(self) if k.startswith('skip_')}
 def invoke(self,name):
  cb=self.table.get(name)
  if cb: cb()
 def do_save(self): open('y')
 def skip_it(self): open('z')
class Foreign:
 def data_received(self,data): pass
"""
            }
        )
        names = {e[3] for e in r['graph']['entries'] if e[1] == 'callbacks.py'}
        self.assertEqual(names, {'Site.data_received', 'Site.do_save'})

    def test_injection_and_local_operation(self):
        r = self.build(
            {
                'main.py': """class Output:
 def write_text(self,data): self.buffer.append(data)
class Other:
 def write_text(self,data): pass
def use(out): out.write_text('x')
def ambiguous(out): out.write_text('x')
def run():
 use(out=Output())
 ambiguous(Output())
 ambiguous(Other())
"""
            }
        )
        ops = {e[2]: e[4] for e in r['graph']['effects'] if e[1] == 'main.py'}
        self.assertEqual(ops[5], 'local method (effect unknown)')
        self.assertEqual(ops[6], 'file-write')

    @skipUnless(COMPILER, 'install the optional compiler adapter')
    def test_typescript_injection(self):
        r = self.build(
            {
                'io.ts': """import * as fs from 'node:fs'
export function send(io:typeof fs){ const x='π'; io.writeFileSync('UNPUBLISHED',x) }
export function other(io:{writeFileSync(x:string):void}){io.writeFileSync('x')}
"""
            }
        )
        self.assertEqual(
            [(e[2], e[3]) for e in r['graph']['effects'] if e[1] == 'io.ts'], [(2, 'fs.writeFileSync')]
        )
        self.assertTrue(r['facts']['semantic']['typescript'][0][3])

    @skipUnless(COMPILER, 'install the optional compiler adapter')
    def test_recover(self):
        code = b"""export class List {
 values(x:string): Generator<string,void,void>
 *values(x:string){yield x}
}"""
        u = review_scan._parse('src.ts', code)
        self.assertTrue(u)
        self.assertEqual(u.repairs, [2])
        self.assertIsNone(review_scan._parse('bad.ts', b'export class { bad ('))

    def test_c_header_scope(self):
        r = self.build(
            {
                'a/api.h': 'extern "C" { int sink(void); }',
                'a/unit.c': '#include "api.h"\nint sink(void){return write(1,b,n);}',
                'b/mock.c': 'int sink(void){return 1;}',
            }
        )
        self.assertEqual([e[1] for e in r['graph']['entries'] if e[3] == 'sink'], ['a/unit.c'])

    def test_build_options(self):
        def read(*args):
            return clang_calls.build_units(
                [{'file': 'foo.c', 'directory': '.', 'arguments': ['fake', '-c', 'foo.c', *args]}],
                self.clone,
                {'foo.c'},
            )

        self.assertEqual(
            read('-I', 'inc', '-DFLAG=1', '-o', 'foo.o'), {'foo.c': ['-I/source/inc', '-DFLAG=1']}
        )
        for flag in ('-I../etc', '-I/usr/include', '@flags', '-Xclang', '-fplugin=bad', '-include'):
            with self.assertRaises(ValueError):
                read(flag)

    @skipUnless(find_spec('clang'), 'isolated libclang worker only')
    def test_real_compilation_database(self):
        self.build(
            {
                'api.h': 'int sink(void);',
                'live.c': '#include "api.h"\n#ifdef FEATURE\nint sink(void){return 1;}\n#endif',
                'stub.c': 'int sink(void){return 0;}',
                'entry.c': '#include "api.h"\nint main(void){return sink();}',
            }
        )
        db = self.base / 'compile_commands.json'
        db.write_text(
            json.dumps(
                [
                    {
                        'directory': '.',
                        'file': file,
                        'arguments': ['must-not-run', '-DFEATURE=1', '-c', file],
                    }
                    for file in ('live.c', 'entry.c')
                ]
            )
        )
        inc = self.base / 'empty'
        inc.mkdir()
        result = clang_calls.resolve(self.clone, core.read(self.report), [str(inc)], database=db)
        self.assertEqual(result['edges'], [['entry.c', 2, 23, 'sink', 'live.c', 3]])
        self.assertIn('stub.c', result['omitted'])

    @skipUnless(COMPILER, 'install the optional compiler adapter')
    def test_contextual(self):
        js = """import {readFileSync} from 'fs'
interface IO {readFileSync(x:string):unknown}
const impl:IO={readFileSync}
export function f(arg:IO){arg.readFileSync('x')}
"""
        self.assertEqual(review_typescript.inspect(js, '.ts')['calls'][0][3], 'possible provider')
        self.assertFalse(
            review_typescript.inspect(js + 'const other:IO={readFileSync(x){return x}}', '.ts')['calls']
        )


class Holdout(test_phase13.Holdout):
    phase = 'phase14'
    audit = 'audit-{mode}.json'
    previous = (*test_phase13.Holdout.previous, 'phase13/projects')

    def test_compare_category(self):
        from unittest.mock import patch

        from tools.compare_attribution import compare

        def data(category, column):
            graph = {
                'ids': ['id'],
                'effects': [['op', 'src.py', 1, 'x.write_text', category, 0, 0]],
                'reverse': [[]],
                'forward': [],
                'snapshot': 'v',
            }
            return {
                'release': {'commit': 'a'},
                'review': {'graph': graph, 'functions': [{'spans': [[column, 1, 7]]}]},
            }

        a, b = data('file-write', 1), data('local method', 1)
        with self.assertRaises(ValueError):
            compare(a, b)
        with self.assertRaises(ValueError):
            compare(a, data('file-write', 2), track_categories=True)
        with patch('tools.compare_attribution.explain', return_value={'indices': {}}):
            self.assertEqual(
                compare(a, b, track_categories=True)['changed_categories'],
                [[0, 'file-write', 'local method']],
            )
