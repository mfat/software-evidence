"""Summarize an already verified site and check both indexes independently."""

import json
import sys
from pathlib import Path

from portal.core import read, require


def summary(path):
    report = read(path)
    review = report['review']
    graph = review['graph']
    entries = graph['entries']
    effects = graph['effects']
    functions = review['functions']
    reverse = graph['reverse']
    require(len(reverse) == len(effects) == len(graph['reasons']), 'Missing operation')
    require(len(graph['forward']) == len(entries), 'Missing trigger')
    require(
        [row[0] for row in effects[: len(report['release']['calls'])]]
        == [row['id'] for row in report['release']['calls']],
        'Inventory mismatch',
    )
    links = set()
    for i, flow in enumerate(graph['forward']):
        for effect, chain in flow['hits']:
            require(
                chain[0] == entries[i][-1] and chain[-1] == effects[effect][5], 'Wrong path endpoints'
            )
            for k, caller in enumerate(chain[:-1]):
                require(
                    any(row[2] == chain[k + 1] for row in functions[caller]['calls']), 'Missing edge'
                )
            require((i, effect) not in links, 'Duplicate path')
            links.add((i, effect))
    require(links == {(i, j) for j, ids in enumerate(reverse) for i in ids}, 'Reverse lookup differs')
    require(
        sorted(file for group in graph['components'].values() for file in group['files'])
        == sorted(f['path'] for f in report['release']['files']),
        'Missing component files',
    )
    return {
        'commit': report['release']['commit'],
        'snapshot': graph['snapshot'],
        'generator': report['generator']['sha256'],
        'entries': len(entries),
        'unresolved_entries': sum(e[-1] is None for e in entries),
        'effects': len(effects),
        'with_trigger': sum(bool(row) for row in reverse),
        'unattributed': sum(not row for row in reverse),
        'paths': len(links),
        'limited': sum(r['truncated'] for r in graph['forward']),
        'directories': len(graph['components']),
        'suggestions': len(graph['suggestions']),
        'cycles': len(graph['cycles']),
        'html_bytes': path.with_name('review.html').stat().st_size,
    }


if __name__ == '__main__':
    files = sorted(Path(sys.argv[1]).glob('*/report.json'))
    require(files, 'No reports')
    print(json.dumps({path.parent.name: summary(path) for path in files}, indent=2))
