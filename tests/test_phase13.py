"""Portable controls for Phase 13."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless

from portal import review_ecma, review_flows, review_scope
from tests import test_phase12


class Discovery(TestCase):
    setUp = test_phase12.Independent.setUp
    git = test_phase12.Independent.git
    cli = test_phase12.Independent.cli
    build = test_phase12.Independent.build

    def sources(self, r, path, line):
        g = r['graph']
        (k,) = [i for i, e in enumerate(g['effects']) if e[1:3] == [path, line]]
        return {g['entries'][j][3] for j in g['reverse'][k]}

    @skipUnless(test_phase12.PARSERS, 'optional ECMAScript parser')
    def test_accessor(self):
        r = self.build(
            {
                'box.ts': """import fs from 'node:fs'
export class Box {
 private get data(){return fs.readFileSync('UNPUBLISHED')}
 private set data(v: Buffer){fs.writeFileSync('UNPUBLISHED',v)}
 read(){return this.data}
 save(v: Buffer){this.data=v}
 ignore(other: Box){return other.data}
}
"""
            }
        )
        self.assertEqual(self.sources(r, 'box.ts', 3), {'Box.read'})
        self.assertEqual(self.sources(r, 'box.ts', 4), {'Box.save'})

    @skipUnless(test_phase12.PARSERS, 'optional ECMAScript parser')
    def test_async(self):
        r = self.build(
            {
                'worker.mjs': """import {promisify as wrap} from 'node:util'
import {readFile as get} from 'node:fs'
const load=wrap(get)
export async function a(){return await load('UNPUBLISHED')}
export async function b(){return wrap(get)('UNPUBLISHED')}
"""
            }
        )
        for line, name in ((4, 'a'), (5, 'b')):
            self.assertEqual(self.sources(r, 'worker.mjs', line), {name})
        for src in [
            "const wrap=require('other').promisify;wrap(fs.readFile)(x)",
            "const {promisify}=require('util');function f(promisify){promisify(fs.readFile)(x)}",
            "const {promisify}=require('util');const l=promisify(fs.readFile);l=other;l(x)",
        ]:
            self.assertFalse(review_ecma.scan('x.js', "const fs=require('fs');" + src))

    def test_transport(self):
        r = self.build(
            {
                'worker.py': """from asyncio import Transport as T
class Pipe:
 def attach(self,channel:T): self.out=channel
 def flush(self): self.out.write(b'UNPUBLISHED')
class Other:
 def attach(self,channel:T): self.out=channel
 def reset(self): self.out=unknown
 def flush(self): self.out.write(b'UNPUBLISHED')
def emit(out:T): out.write(b'UNPUBLISHED')
def wrong(out): out.write(b'UNPUBLISHED')
"""
            }
        )
        self.assertEqual(
            [e[2] for e in r['graph']['effects'] if e[1] == 'worker.py' and e[4] == 'network'], [4, 9]
        )

    def test_literal(self):
        r = self.build(
            {
                'mode.py': """__all__=['off','on','mixed']
def off(): helper(False)
def on(): helper(True)
def mixed(x):
 helper(False)
 helper(x)
def helper(enabled):
 if enabled: open('UNPUBLISHED')
 else: open('UNPUBLISHED')
"""
            }
        )
        self.assertEqual(self.sources(r, 'mode.py', 8), {'on', 'mixed'})
        self.assertEqual(self.sources(r, 'mode.py', 9), {'off', 'mixed'})

    @skipUnless(find_spec('tree_sitter_c'), 'optional C parser')
    def test_null(self):
        r = self.build(
            {
                'lib.h': 'void canceled(void); void maybe(char *src);',
                'lib.c': """#include "lib.h"
static void send_it(State *ctx, char *p) {
 if (p == NULL) { ctx->addr = NULL; } else { ctx->addr = p; }
 for (int i=0;i<5;i++) {
   if(ctx->addr) send(fd,data,len,0);
 }
 ctx->addr = recover();
 if(ctx->addr) send(fd,data,len,0);
}
void canceled(void){ send_it(ctx,NULL); }
void maybe(char *src){ send_it(ctx,src); }
""",
            }
        )
        self.assertEqual(self.sources(r, 'lib.c', 5), {'maybe'})
        self.assertEqual(self.sources(r, 'lib.c', 8), {'maybe', 'canceled'})

    def test_alternate(self):
        adj = {0: {1, 2}, 1: {3}, 2: {1}}
        fn = [{}, {'calls': [[2, 'dispatch', 3]]}, {}, {}]
        flows, _ = review_flows.routes([[0]], adj, [3], {}, excluded=[[0, 1, 0, 1]], fn=fn, sites=[0])
        self.assertEqual(flows[0]['hits'], [[0, [0, 2, 1, 3]]])

    def test_scope(self):
        for p in ('test.c', 'spec.js', 'src/sample.spec.ts', 'test-io.c'):
            self.assertEqual(review_scope.classify(p), 'test')
        for p in ('.eslintrc.js', 'vite.config.ts', 'nested/rollup.config.mjs'):
            self.assertEqual(review_scope.classify(p), 'utility')
        for p in ('contest.c', 'testament.ts', 'config.js'):
            self.assertEqual(review_scope.classify(p), review_scope.FIRST)


class Holdout(TestCase):
    phase = 'phase13'
    audit = 'audit.json'
    previous = ('projects', 'phase12/projects', 'evaluation/projects')

    def test_pins_and_scoring(self):
        import hashlib
        from collections import Counter
        from pathlib import Path

        from portal.core import read
        from tools.flow_benchmark import aggregate, metrics

        root = Path(__file__).resolve().parents[1]
        data = root / 'data' / self.phase
        evidence = root / 'evidence'
        labels = read(data / 'labels.json')
        self.assertEqual(
            hashlib.sha256((data / 'labels.json').read_bytes()).hexdigest(),
            (data / 'labels.sha256').read_text().split()[0],
        )
        earlier = {
            read(p)['repo'].lower()
            for folder in self.previous
            for p in (root / 'data' / folder).glob('*.json')
        }
        for mode in ('old', 'hold'):
            rows = read(evidence / f'{self.phase}-{mode}.json')
            self.assertEqual(rows.keys(), labels.keys())
            self.assertEqual(
                aggregate(rows, read(data / self.audit.format(mode=mode))),
                read(evidence / f'{self.phase}-{mode}-pooled.json'),
            )
            for name, r in rows.items():
                pin = read(data / 'projects' / f'{name}.json')
                self.assertNotIn(pin['repo'].lower(), earlier)
                self.assertEqual(pin['commit'], r['commit'])
                self.assertEqual(labels[name]['commit'], r['commit'])
                if mode == 'hold':
                    self.assertEqual((data / 'generator.sha256').read_text().strip(), r['generator'])
                counts = Counter()
                for pair, (code, reason) in zip(labels[name]['pairs'], r['results'], strict=True):
                    found = reason == 'found'
                    self.assertEqual(
                        code, ('T' if found == pair[-1] else 'F') + ('P' if found else 'N')
                    )
                    counts[code] += 1
                self.assertEqual(metrics(counts), r['metrics'])
