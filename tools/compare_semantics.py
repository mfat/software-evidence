"""Measure churn on identical operations and select new links for manual inspection."""

import hashlib
import json
import sys
from pathlib import Path

from portal.core import read, require

from .benchmark import project_ids


def compare(before, after):
    require(before['release']['commit'] == after['release']['commit'], 'Different releases')
    old, new = before['review'], after['review']

    def ops(review):
        graph = review['graph']
        return {
            tuple(row[1:7]): bool(reverse)
            for row, reverse in zip(graph['effects'], graph['reverse'], strict=True)
        }

    first, last = ops(old), ops(new)
    require(
        first.keys() == last.keys() and len(first) == len(new['graph']['effects']), 'Operation drift'
    )
    meta = new['facts']['semantic']
    fns = new['functions']
    sites = []
    for i, j, rule in meta['edges']:
        caller = fns[i]
        line, name, k = caller['calls'][j]
        dest = fns[k]
        sites.append((caller['path'], line, name, dest['path'], dest['name'], dest['line'], rule))
    sites.sort(key=lambda x: hashlib.sha256(str(x[:3]).encode()).hexdigest())
    return {
        'commit': after['release']['commit'],
        'gained': sum(last[k] and not first[k] for k in first),
        'lost': sum(first[k] and not last[k] for k in first),
        'additional_links': len(sites),
        'external_candidates': len(meta['external']),
        'unsupported': meta['unsupported'],
        'inspect': sites[:6],
    }


if __name__ == '__main__':
    print(
        json.dumps(
            {
                project: compare(*(read(Path(root) / project / 'report.json') for root in sys.argv[1:]))
                for project in project_ids(*sys.argv[1:])
            },
            indent=2,
        )
    )
