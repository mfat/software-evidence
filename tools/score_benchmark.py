"""Score a saved human audit only against the exact sampled source locations."""

import json
import sys
from collections import Counter
from pathlib import Path

from portal.core import encode, read, require, sha


def score(results, labels):
    require(set(results) == set(labels), 'Different projects')
    scores = {}
    for project, row in results.items():
        review = labels[project]
        require(
            review['commit'] == row['commit'] and review['sample_digest'] == sha(encode(row['sample'])),
            'Changed release or sample. Review again.',
        )
        scores[project] = {}
        for category, cases in row['sample'].items():
            verdicts = review[category]
            require(
                len(verdicts) == len(cases) and set(verdicts) <= {'supported', 'wrong', 'ambiguous'},
                'Invalid or missing labels',
            )
            counts = Counter(verdicts)
            scores[project][category] = {
                'total': len(cases),
                'supported': counts['supported'],
                'wrong': counts['wrong'],
                'ambiguous': counts['ambiguous'],
                'supported_fraction': counts['supported'] / len(cases) if cases else None,
            }
    return scores


if __name__ == '__main__':
    print(json.dumps(score(*(read(Path(p)) for p in sys.argv[1:])), indent=2))
