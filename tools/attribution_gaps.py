"""Group every unlinked operation by index within its pinned snapshot."""

import json
import sys
from collections import defaultdict
from pathlib import Path

from portal.core import read, require
from portal.review_gaps import classify


def explain(report):
    review = report['review']
    graph = review['graph']
    reasons = classify(
        review['functions'],
        review['events'],
        graph['entries'],
        graph['effects'],
        graph['reverse'],
        review['facts']['semantic']['external'],
        review['facts']['semantic'].get('excluded', []),
    )
    if graph['settings']['adapter'] in (
        'source-v3',
        'source-v4',
        'source-v5',
        'source-v6',
        'source-v7',
    ):
        require(reasons == graph['reasons'], 'Gap labels differ')
    groups = defaultdict(list)
    for i, label in enumerate(reasons):
        if label != 'attributed':
            groups[label].append(i)
    return {
        'commit': report['release']['commit'],
        'snapshot': graph['snapshot'],
        'counts': {k: len(v) for k, v in sorted(groups.items())},
        'indices': dict(sorted(groups.items())),
    }


if __name__ == '__main__':
    data = {p.parent.name: explain(read(p)) for p in sorted(Path(sys.argv[1]).glob('*/report.json'))}
    require(data, 'Missing reports')
    print(json.dumps(data))
