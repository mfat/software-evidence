"""Offline regression controls for complete, independent assignments."""
from collections import Counter
import unittest

from portal import core
from tools.assignment_score import ROOT, check_recall, records, sample


class CompleteTrial(unittest.TestCase):
    def test_pins_and_submissions(self):
        older = {row['repo'].lower() for row in core.read(ROOT.parent/'trial/pins.json')}
        pins = core.read(ROOT/'pins.json')
        names = {p['repo'].lower() for p in pins}
        self.assertEqual(len(names), 20)
        self.assertFalse(older & names)
        results = core.read(ROOT/'results.json')
        pooled = Counter()
        for pin, project in zip(pins, results['projects'], strict=True):
            self.assertEqual(pin['repo'], project['repo'])
            name = pin['repo'].split('/')[1]
            row = project['counts']
            pooled.update(row)
            self.assertEqual(row['files'], row['parsed'] + row['unsupported'] + row['parse_failures'])
            self.assertEqual(row['total'], row['text'] + row['operations'])
            self.assertEqual(row['operations'], row.get('call', 0))
            self.assertLessEqual(row['both'], row['union'])
            headers = set()
            for label in 'AB':
                prefix = label+'_'
                root = ROOT/'readings'/label
                blind = (root/(name+'.blind')).read_bytes()
                head, *work = (root/(name+'.work')).read_text().splitlines()
                digest, binding = head.split()
                self.assertEqual(binding, core.sha(blind))
                headers.add((digest, blind.splitlines()[0]))
                tasks = [s.split()[0] for s in work if s.strip()]
                self.assertEqual(len(tasks), len(set(tasks)))
                for key, n in [('Q', 21), ('G', row['groups'])]:
                    self.assertEqual({t for t in tasks if t.startswith(key) and '.' not in t},
                                     {key+str(i+1) for i in range(n)})
                self.assertEqual(row[prefix+'classified'], row['total'])
                self.assertEqual(row[prefix+'assigned'], row['groups'])
                self.assertEqual(sum(row.get(prefix+k, 0) for k in ('cite','search','open')), 21)
            self.assertEqual(len(headers), 1)
        self.assertEqual(dict(pooled), results['pooled'])

    def test_labels(self):
        facts = records(ROOT/'reference.tsv')
        labels = records(ROOT/'recall.tsv')
        self.assertEqual([r[:2] for r in facts], [r[:2] for r in labels])
        self.assertEqual(len(facts), 40)
        pooled = core.read(ROOT/'results.json')['pooled']
        for i, reader in enumerate('AB', 2):
            self.assertEqual(sum(r[i] != '-' for r in labels), pooled[reader+'_recovered'])
            self.assertEqual(sum(r[i].startswith('D') for r in labels), pooled[reader+'_blind_recovered'])
        self.assertEqual(sum('-' not in r[2:] for r in labels), pooled['both'])
        self.assertEqual(sum(r[2:] != ['-', '-'] for r in labels), pooled['union'])
        items = records(ROOT/'audit.tsv')
        self.assertEqual(len(items), len({(k, ident) for k, ident, _, _ in items}))
        observed = Counter((ident[0], verdict) for _, ident, verdict, _ in items)
        for reader in 'AB':
            for verdict in ('supported','incorrect','inconclusive'):
                self.assertEqual(observed[reader, verdict], sum(
                    pooled.get(f'{reader}_{kind}_{verdict}', 0) for kind in ('call','text','discovery')))

    def test_source_controls(self):
        item = ('text', 'example', 10, 11, 'test', 'Observed text', 'auxiliary')
        candidates = {'G1.1': item, 'D1': ('discovery', *item[1:])}
        self.assertEqual(list(sample({})), [])
        self.assertEqual(list(sample(candidates)), ['D1', 'G1.1'])
        candidates['G2.1'] = ('call', *item[1:])
        self.assertEqual(list(sample(candidates)), ['D1', 'G2.1'])
        facts = [('example:11-12', 'Fact', 'D1', '-')]
        self.assertEqual(check_recall(candidates, facts, 0), {0})
        self.assertEqual(check_recall(candidates, facts, 1), set())
        for wrong in ('other:10-11', 'example:12-13'):
            with self.assertRaises(ValueError):
                check_recall(candidates, [(wrong, 'Fact', 'G2.1', '-')], 0)
