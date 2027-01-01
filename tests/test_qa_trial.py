"""Check committed cohort accounting without target checkouts or a model."""
import unittest
from collections import Counter

from portal import core
from tools.qa_compare import decisions
from tools.qa_trial import ROOT


class Trial(unittest.TestCase):
    def test_pins_and_accounting(self):
        pins = core.read(ROOT/'pins.json')
        self.assertEqual(Counter(r['group'] for r in pins), {'pilot': 6, 'fresh': 20})
        self.assertEqual(len({p['repo'] for p in pins}), 26)
        first, second, comparison = (core.read(ROOT/p) for p in
                                     ('results.json', 'second-results.json', 'comparison.json'))
        for p, a, b, c in zip(pins, first, second, comparison, strict=True):
            with self.subTest(repo=p['repo']):
                self.assertEqual({p['repo'], a['repo'], b['repo'], c['repo']}, {p['repo']})
                self.assertEqual(a['request'], b['request'])
                self.assertEqual(a['analyzer'], b['analyzer'])
                for r in (a, b):
                    self.assertEqual(r['behavior'] + r['standard'] + r['unsure'], 21)
                    self.assertEqual(sum(r[k] for k in ('citations_matched','needs_review',
                                                       'no_search_hits','rejected')), 21)
                    self.assertEqual(sum(r['analyzer'].get(k, 0)
                                         for k in ('parsed','parse_failures','without_adapter')), r['files'])
                agreement = c['agreement']
                self.assertEqual(agreement['both_unsure'] + agreement['either_answered'], 21)
                self.assertEqual(sum(c['judgments'].values()), a['claims'])
                self.assertLessEqual(agreement['same_span_questions'], agreement['both_found'])

    def test_source_selections(self):
        for name, results in [('reader.tsv', 'results.json'), ('second.tsv', 'second-results.json')]:
            rows = (ROOT/name).read_text().splitlines()
            counts = Counter()
            quotes = Counter()
            for line in rows:
                key, topic, spans, answer = line.split('\t')
                self.assertTrue(topic and answer)
                counts[key] += 1
                quotes[key] += len(spans.split(','))
            for r in core.read(ROOT/results):
                key = r['repo'].split('/')[1]
                self.assertEqual(counts.pop(key), r['claims'])
                self.assertEqual(quotes.pop(key), r['references'])
            self.assertFalse(counts)
        audit = decisions(ROOT/'judgments.tsv', ROOT/'reader.tsv')
        observed = Counter(v[0] for v in audit.values())
        expected = Counter()
        for row in core.read(ROOT/'comparison.json'):
            expected.update(row['judgments'])
        self.assertEqual(observed, expected)
