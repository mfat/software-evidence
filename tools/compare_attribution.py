"""Measure recovery per original gap and select new witnesses for source review."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from portal.core import read, require

from .attribution_gaps import explain
from .benchmark import project_ids


def compare(before, after, *, track_categories=False):
    a, b = before['review'], after['review']
    old, new = a['graph'], b['graph']

    def location(review, r):
        if not track_categories:
            return r[1:7]
        owner, j = r[5:7]
        span = review['functions'][owner]['spans'][j] if owner is not None else r[4]
        return [*r[1:4], owner, j, span]

    require(
        before['release']['commit'] == after['release']['commit']
        and old['ids'] == new['ids']
        and [location(a, r) for r in old['effects']] == [location(b, r) for r in new['effects']],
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
        **(
            {
                'changed_categories': [
                    [i, left[4], right[4]]
                    for i, (left, right) in enumerate(zip(old['effects'], new['effects'], strict=True))
                    if left[4] != right[4]
                ]
            }
            if track_categories
            else {}
        ),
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sites', nargs=2)
    parser.add_argument('--track-categories', action='store_true')
    args = parser.parse_args()
    print(
        json.dumps(
            {
                name: compare(
                    *(read(Path(root) / name / 'report.json') for root in args.sites),
                    track_categories=args.track_categories,
                )
                for name in project_ids(*args.sites)
            },
            indent=2,
        )
    )
