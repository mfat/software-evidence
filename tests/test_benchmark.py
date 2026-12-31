"""Corpus comparisons should fail closed on changed populations and stale audits."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from portal.core import read
from tools.benchmark import compare, project_ids
from tools.score_benchmark import score


class Benchmarks(TestCase):
    def test_scopes(self):
        with TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / name for name in ('old', 'new'))
            for site in [a, b]:
                (site / 'example').mkdir(parents=True)
                (site / 'example' / 'report.json').touch()
            self.assertEqual(project_ids(a, b), ['example'])
            (b / 'extra').mkdir()
            (b / 'extra' / 'report.json').touch()
            with self.assertRaises(ValueError):
                project_ids(a, b)

    def test_churn_and_repeated_sites(self):
        def report(rows):
            effects = [['id', 'example.py', 1, n, 'file-read'] for n, h in rows]
            return {
                'project': {},
                'release': {'commit': 'pin'},
                'review': {
                    'graph': {'effects': effects, 'reverse': [[1] if h else [] for n, h in rows]}
                },
            }

        x = report([('get', False), ('get', True), ('old', True)])
        y = report([('get', True), ('get', False), ('new', False)])
        self.assertEqual(
            compare(x, y),
            {
                'common': 2,
                'gained': 1,
                'lost': 1,
                'removed': 1,
                'removed_attributed': 1,
                'added': 1,
                'added_attributed': 0,
            },
        )
        x['release']['commit'] = 'moved'
        with self.assertRaises(ValueError):
            compare(x, y)

    def test_audit_integrity(self):
        directory = Path(__file__).resolve().parents[1] / 'evidence'

        def load(label):
            return read(directory / ('phase11-' + label + '.json'))

        labels = load('labels')
        results = load('after')
        self.assertEqual(score(results, labels), load('scores'))
        self.assertEqual(score(load('before'), labels), load('scores'))
        next(iter(results.values()))['sample']['paths'].append([])
        with self.assertRaises(ValueError):
            score(results, labels)
