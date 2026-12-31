"""Measure recovery per original gap and select new witnesses for source review."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from portal.core import read, require

from .attribution_gaps import explain
from .benchmark import project_ids


def compare(before, after):
    a, b = before['review'], after['review']
    old, new = a['graph'], b['graph']
    require(
        before['release']['commit'] == after['release']['commit']
        and old['ids'] == new['ids']
        and [r[1:7] for r in old['effects']] == [r[1:7] for r in new['effects']],
        'Operation scope changed',
    )
    reasons = explain(before)['indices']
    gained = {
        i
        for i, (left, right) in enumerate(zip(old['reverse'], new['reverse'], strict=True))
        if right and not left
    }
    lost = [
        i
        for i, (left, right) in enumerate(zip(old['reverse'], new['reverse'], strict=True))
        if left and not right
    ]
    chosen = {}
    for j, flow in enumerate(new['forward']):
        for i, path in flow['hits']:
            if i in gained:
                choice = (len(path), j, path)
                chosen[i] = min(choice, chosen.get(i, choice))
    require(chosen.keys() == gained, 'Missing witnesses')

    def key(i):
        return hashlib.sha256(old['effects'][i][0].encode()).digest()

    sample = []
    for i in sorted(gained, key=key)[:6]:
        _, j, path = chosen[i]
        sample.append(
            {
                'index': i,
                'entry': new['entries'][j][:4],
                'chain': [[b['functions'][k][col] for col in ('path', 'line', 'name')] for k in path],
                'operation': new['effects'][i][1:4],
            }
        )
    return {
        'commit': before['release']['commit'],
        'before': old['snapshot'],
        'after': new['snapshot'],
        'recovered': len(gained),
        'lost': lost,
        'by_reason': {label: len(gained.intersection(ids)) for label, ids in reasons.items()},
        'shortest_trigger': dict(
            sorted(Counter(new['entries'][j][0] for _, j, _ in chosen.values()).items())
        ),
        'sample': sample,
    }


if __name__ == '__main__':
    print(
        json.dumps(
            {
                name: compare(*(read(Path(root) / name / 'report.json') for root in sys.argv[1:]))
                for name in project_ids(*sys.argv[1:])
            },
            indent=2,
        )
    )
