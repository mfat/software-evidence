"""Experimental, deterministic file groups. No effect on graph reachability."""

import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath


def suggest(functions, edges, facts, scope):
    # Collapse repeated module relationships before scoring. A reciprocal
    # strongest neighbour is required, so a shared utility cannot join all files.
    relations = set()
    for i, targets in edges.items():
        for j in targets:
            a, b = functions[i]['path'], functions[j]['path']
            if a != b:
                relations.add((a, b, 'call'))
    for a, _, module, _, _ in facts['imports']:
        b = module + '.py'
        if a != b and b in scope:
            relations.add((a, b, 'import'))
    scores = defaultdict(Counter)
    for a, b, kind in sorted(relations):
        weight = 2 if kind == 'call' else 1
        scores[a][b] += weight
        scores[b][a] += weight
    best = {}
    for a, row in scores.items():
        rank = row.most_common(2)
        if len(rank) == 1 or rank[0][1] > rank[1][1]:
            best[a] = rank[0][0]
    pairs = []
    for a, b in sorted(best.items()):
        if a < b and best.get(b) == a:
            names = [PurePosixPath(x).stem for x in (a, b)]
            words = [set(re.findall('[a-z0-9]+', name.lower())) for name in names]
            common = sorted(words[0] & words[1])
            pairs.append([' '.join(common) or ' / '.join(names), a, b, scores[a][b]])
    return pairs
