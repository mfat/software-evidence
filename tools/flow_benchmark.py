"""Score source-labeled pairs on replayed sites. Run only on trusted evaluation data."""

import argparse
import hashlib
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path

from portal.core import read, require
from portal.review_scope import FIRST

from .benchmark import project_ids, rank
from .check_discovery import summary


def metrics(counts):
    tp, fp, fn, tn = (counts.get(k, 0) for k in ('TP', 'FP', 'FN', 'TN'))
    return {
        'TP': tp,
        'FP': fp,
        'FN': fn,
        'TN': tn,
        'precision': tp / (tp + fp) if tp + fp else None,
        'recall': tp / (tp + fn) if tp + fn else None,
    }


def score(report, labels):
    require(report['release']['commit'] == labels['commit'], 'Label revision mismatch')
    review = report['review']
    g = review['graph']
    fn = review['functions']

    def ref(i):
        f = fn[i]
        return [f['path'], f['line'], f['name']]

    defs = defaultdict(list)
    sites = defaultdict(list)
    for i in range(len(fn)):
        defs[tuple(ref(i))].append(i)
    for k, e in enumerate(g['effects']):
        sites[e[1], e[2], e[3].split('.')[-1]].append(k)
    roots = {e[-1] for e in g['entries']}
    seen = set()
    results = []
    for row in labels['pairs']:
        require(
            len(row) == 7
            and type(row[6]) is bool
            and all(type(row[i]) is int and row[i] > 0 for i in (1, 4))
            and all(isinstance(row[i], str) and row[i] for i in (0, 2, 3, 5)),
            'Invalid pair',
        )
        key = tuple(row[:6])
        require(key not in seen, 'Duplicate pair')
        seen.add(key)
        start = defs[key[:3]]
        end = sites[key[3:]]
        if len(start) != 1:
            reason = 'missing or ambiguous definition'
        elif len(end) != 1:
            reason = 'missing or ambiguous site'
        elif start[0] not in roots:
            reason = 'no entry'
        elif any(g['entries'][j][-1] == start[0] for j in g['reverse'][end[0]]):
            reason = 'found'
        else:
            reason = 'no path'
        found = reason == 'found'
        results.append([('T' if row[6] == found else 'F') + ('P' if found else 'N'), reason])
    out = {
        'metrics': metrics(Counter(r[0] for r in results)),
        'results': results,
        'operations': len(g['effects']),
        'covered': sum(map(bool, g['reverse'])),
    }
    if 'scope' in g:
        scope = g['scope']
        eligible = {tuple(pair) for pair in scope['first']}
        choices = {}
        for j, flow in enumerate(g['forward']):
            for k, path in flow['hits']:
                if (j, k) in eligible:
                    candidate = (len(path), j, path)
                    choices[k] = min(choices.get(k, candidate), candidate)
        rows = []
        for k, (_, j, path) in choices.items():
            edges = [
                next(line for line, _, dst in fn[a]['calls'] if dst == b)
                for a, b in itertools.pairwise(path)
            ]
            rows.append([*g['effects'][k][1:4], k, g['entries'][j][:4], list(map(ref, path)), edges])
        out.update(
            scope=scope['counts'],
            first_party=scope['counts'].get(FIRST, [0, 0])[1],
            first_party_covered=len(choices),
            sample=sorted(rows, key=rank)[:5],
        )
    return out


def measure(site, labels):
    require(set(project_ids(site)) == labels.keys(), 'Registry mismatch')
    result = {}
    for name in sorted(labels):
        path = site / name / 'report.json'
        info = summary(path)
        report = read(path)
        result[name] = {
            'generator': info['generator'],
            'commit': info['commit'],
            'files': len(report['release']['files']),
            **score(report, labels[name]),
        }
    return result


def aggregate(projects, audit=None):
    if audit is not None:
        require(projects.keys() == audit.keys(), 'Sample registry mismatch')
    totals = Counter()
    for name, row in projects.items():
        if not row['files']:
            continue
        for key in ('operations', 'covered', 'first_party', 'first_party_covered'):
            if key in row:
                totals[key] += row[key]
        for key in ('TP', 'FP', 'FN', 'TN'):
            totals[key] += row['metrics'][key]
        if audit is not None:
            sample = row['sample']
            reviewed = audit[name]['reviews']
            digest = hashlib.sha256(
                json.dumps(sample, separators=(',', ':'), sort_keys=True).encode()
            ).hexdigest()
            require(
                digest == audit[name]['sha256'] and [x[3] for x in sample] == [x[0] for x in reviewed],
                'Stale path audit',
            )
            for _, decision, note in reviewed:
                require(
                    (decision is None or type(decision) is bool)
                    and isinstance(note, str)
                    and note.strip(),
                    'Invalid path audit',
                )
                totals['audited'] += 1
                totals['supported'] += int(decision is True)
                totals['ambiguous'] += int(decision is None)
    out = {
        'empty_inventory': [n for n, r in projects.items() if not r['files']],
        'pairs': metrics(totals),
    }
    for den, num in [
        ('operations', 'covered'),
        ('first_party', 'first_party_covered'),
        ('audited', 'supported'),
    ]:
        if den in totals:
            out[den] = {
                'total': totals[den],
                num: totals[num],
                'fraction': totals[num] / totals[den] if totals[den] else None,
            }
    if audit is not None:
        out['ambiguous'] = totals['ambiguous']
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('labels', type=Path)
    parser.add_argument('--audit', type=Path)
    parser.add_argument('--aggregate', action='store_true')
    opts = parser.parse_args()
    rows = measure(opts.site, read(opts.labels))
    if opts.aggregate or opts.audit:
        rows = aggregate(rows, read(opts.audit) if opts.audit else None)
    print(json.dumps(rows, indent=2))
