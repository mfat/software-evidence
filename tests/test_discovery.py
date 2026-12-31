"""Portable acceptance cases for deterministic discovery and supplied evidence."""

import ast
import copy
from unittest import TestCase

from portal import (
    core,
    review_artifacts,
    review_flows,
    review_values,
    workflow_receipts,
)
from tests import test_project_cli as fixtures


class Discovery(TestCase):
    setUp = fixtures.Portable.setUp
    git = fixtures.Portable.git
    cli = fixtures.Portable.cli

    def build(self):
        marker = self.base / 'unsafe'
        (self.clone / 'pkg').mkdir()
        (self.clone / 'pkg/__init__.py').write_text('')
        (self.clone / 'pkg/io.py').write_text("""def store(path):
    alias = path
    open(alias, 'w')
def unused():
    open("unused")
""")
        (self.clone / 'pkg/main.py').write_text(f"""from .io import store as write
from pathlib import Path
Path({str(marker)!r}).touch()
def save():
    write('name')
def wire(a,b,c):
    a.connect('clicked',save)
    b.clicked.connect(save)
    c.clicked.connect(getattr(c,'dynamic'))
if __name__ == '__main__':
    save()
""")
        (self.clone / 'entry.py').write_text("""import pkg.io as io
def launch():
    io.store('x')
def register():
    GLib.idle_add(launch)
""")
        (self.clone / 'helper.c').write_text('int main(void) { getenv("X"); return 0; }')
        (self.clone / 'pyproject.toml').write_text('[project.scripts]\nlaunch="entry:launch"')
        self.git('add', '.')
        self.git('commit', '-qm', 'tagged discovery')
        self.git('tag', 'v3')
        self.add[self.add.index('v2')] = 'v3'
        self.cli(*self.add, '--out', self.site)
        self.cli(
            'check',
            '--registry',
            self.registry,
            '--git',
            'example-client=' + str(self.clone),
            '--site',
            self.site,
            '--replay',
        )
        self.assertFalse(marker.exists())
        return core.read(self.report)

    def test_graph_and_reader(self):
        report = self.build()
        review = report['review']
        g = review['graph']
        self.assertEqual(len(set(g['ids'])), len(g['ids']))
        self.assertEqual(
            {e[0] for e in g['effects'][: len(report['release']['calls'])]},
            {op['id'] for op in report['release']['calls']},
        )
        self.assertEqual(
            sorted(p for grp in g['components'].values() for p in grp['files']),
            sorted(f['path'] for f in report['release']['files']),
        )
        self.assertEqual(
            {e[0] for e in g['entries']}, {'C main', 'scripts', 'main guard', 'registration'}
        )
        effect = next(i for i, e in enumerate(g['effects']) if e[1:3] == ['pkg/io.py', 3])
        self.assertEqual(g['effects'][effect][-1][0], 'parameter')
        self.assertEqual(len(g['reverse'][effect]), 5)
        self.assertTrue(any(e[4] == 'environment' for e in g['effects']))
        self.assertFalse(
            next(g['reverse'][i] for i, e in enumerate(g['effects']) if e[1:3] == ['pkg/io.py', 5])
        )
        self.assertEqual(
            {(i, op) for i, flow in enumerate(g['forward']) for op, _ in flow['hits']},
            {(i, op) for op, ids in enumerate(g['reverse']) for i in ids},
        )
        page = (self.folder / 'review.html').read_text()
        for term in (
            'id="components"',
            'id="unattributed"',
            'href="#trigger-',
            'href="#op-',
            'pkg/io.py#L3',
        ):
            self.assertIn(term, page)
        event = next(e for e in review['events'] if e['control'] == 'a')
        feature = {
            'steps': [
                [event['path'], 'wire', event['line'], 'Registration'],
                [event['path'], 'save', 4, 'Handler'],
            ],
            'event_refs': {'0': event['id']},
        }
        from portal.review import _derive

        rebuilt = _derive(report, review, {'features': [feature]})
        self.assertEqual(rebuilt['graph']['transitions'], [['candidate callback binding']])
        g['reverse'][effect] = []
        self.report.write_bytes(core.encode(report))
        self.cli(
            'verify',
            '--project',
            'example-client',
            '--git',
            self.clone,
            '--report',
            self.report,
            fail=True,
        )

    def test_limits_and_cycles(self):
        adj = {0: {1}, 1: {2}, 2: {1, 3}, 3: {3}}
        self.assertEqual(review_flows.cycles(adj), [[1, 2], [3]])
        paths, partial = review_flows.walk(0, adj, 1, 100)
        self.assertTrue(partial)
        self.assertEqual(paths, {0: [0], 1: [0, 1]})
        forward, reverse = review_flows.routes([[0]], adj, [1, 2], {}, budget=1)
        self.assertTrue(forward[0]['truncated'])
        self.assertEqual(reverse, [[0], []])

    def test_value_and_control_evidence(self):
        tree = ast.parse("""def f(path, condition):
    x = path
    open(x)
    x = "safe"
    open(x)
    if condition:
        x = change(path)
    open(x)
    while condition:
        if condition:
            break
    try:
        use(x)
    except Exception:
        return
""")
        values, _, _ = review_values.analyze(tree)
        self.assertEqual([x[3] for x in values], ['parameter', 'constant', 'unresolved'])
        self.assertTrue(
            {'possible handler', 'iterate', 'Break', 'false'}
            <= {e[1] for e in review_values.control_edges(tree)}
        )

    def test_receipt_requires_complete_variants(self):
        folder = core.BASE / 'evidence/upload-verified'
        pin = core.read(folder / 'sshpilot.json')
        record = core.read(folder / 'sshpilot.workflow.json')
        self.assertEqual(pin['workflow'], core.sha(core.encode(record)))
        workflow_receipts.validate(record, pin)
        for key, bad in [
            ('run', record['runs'][1]['run']),
            ('events', ['handler']),
            ('after', '0' * 64),
            ('error_visible', True),
            ('upload_passed', False),
        ]:
            data = copy.deepcopy(record)
            row = data['runs'][0]
            row[key] = bad
            row['binding'] = workflow_receipts.binding(data, row)
            with self.assertRaises(ValueError):
                workflow_receipts.validate(data, pin)
        for key in ('runner', 'environment', 'commit', 'build'):
            with self.assertRaises(ValueError):
                workflow_receipts.validate({**record, key: '0' * 64}, pin)

    def test_external_jobs_cannot_upgrade_partial_runs(self):
        p = {'repo': 'a/b', 'commit': '0' * 40}
        row = {
            'kind': 'scanner',
            'tool': 'review',
            'version': '1',
            'digest': '1' * 64,
            'scope': '2' * 64,
            'status': 'partial',
            'feature': None,
        }
        data = dict(**p, runs=[row])
        self.assertEqual(review_artifacts._jobs(data, p, {}), data)
        row['status'] = 'passed'
        with self.assertRaises(ValueError):
            review_artifacts._jobs(data, p, {})
        row.update(kind='test', status='failed', feature=0)
        self.assertEqual(
            review_artifacts._jobs(data, p, {'features': [{}]})['runs'][0]['status'], 'failed'
        )

    def test_repeat_bound_to_runner_and_distinct_runs(self):
        runner = core.BASE / 'probes/upload'
        digest = core.sha((runner / 'run.py').read_bytes() + (runner / 'scenario.py').read_bytes())
        runs = set()
        for directory in ('upload-verified', 'upload-repeat'):
            folder = core.BASE / 'evidence' / directory
            pin = core.read(folder / 'sshpilot.json')
            record = review_artifacts.load(folder, {'project': dict(pin, id='sshpilot')}, {}, {})[
                'workflow'
            ]
            self.assertEqual(digest, record['runner'])
            runs.update(row['run'] for row in record['runs'])
        self.assertEqual(len(runs), 6)

    def test_structural_pairing_and_noise(self):
        from portal.review_components import suggest

        files = ['auth/prompt.py', 'credentials/storage.py', 'other.py']
        fn = [{'path': p} for p in files]
        facts = {'imports': []}
        pairs = suggest(fn, {0: {1}, 1: {0}}, facts, files)
        self.assertEqual(pairs[0][1:3], files[:2])
        self.assertEqual(
            pairs, suggest(fn + [{'path': 'unrelated.py'}], {1: {0}, 0: {1}}, facts, files)
        )
        self.assertFalse(suggest(fn, {0: {1, 2}}, facts, files))

    def test_manifest_privacy_and_unsupported_shapes(self):
        from portal.review_bindings import dependencies, scripts

        self.assertEqual(
            dependencies('requirements.txt', b'Example_Package>=1\nhttps://redacted/path\n'),
            [['example-package'], 1],
        )
        self.assertEqual(
            list(scripts(b'[project.scripts]\nlaunch="x.main:start"')),
            [('scripts', 'launch', 'x/main.py', 'start')],
        )
        self.assertEqual(list(scripts(b'project = 7')), [])

    def test_unrelated_objects_and_rebound_instances(self):
        from portal import review_scan

        source = b"""class Worker:
    def go(self): pass
def a():
    w = Worker()
    w.go()
def b():
    w = Worker()
    w = unknown()
    w.go()
def c(Worker):
    w = Worker()
    w.go()
"""
        unit = review_scan._parse('sample.py', source)
        fn = []
        review_scan._link(fn, [], 0, unit)
        self.assertEqual([f['calls'][-1][2] for f in fn[1:]], [0, None, None])

    def test_api_candidates_are_declared_definitions_only(self):
        from portal import review_scan

        unit = review_scan._parse('lib.py', b"__all__=['run','private_literal']\ndef run(): pass\n")
        review_scan._link([], [], 0, unit)
        self.assertEqual(unit.entries, [['declared public API', 'lib.py', 1, 'run', 0]])
