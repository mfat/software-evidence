"""Cross-check portable candidates at the same path, line and spelling."""

import json
import sys
from collections import defaultdict
from pathlib import Path

from portal.core import read, require


def compare(report, clang):
    require(report['release']['commit'] == clang['commit'], 'Wrong Clang release')
    review = report['review']
    functions = review['functions']
    found = defaultdict(set)
    for path, line, col, name, dest, start in clang['edges']:
        found[path, line, name].add((dest, start))
    sites = set()
    conflicts = []
    missing = []
    agreed = 0
    for i, j, rule in review['facts']['semantic']['edges']:
        if rule != 'C header':
            continue
        caller = functions[i]
        line, name, k = caller['calls'][j]
        dest = functions[k]
        site = caller['path'], line, name
        require(site not in sites, 'Ambiguous portable site')
        sites.add(site)
        targets = found.get(site)
        if not targets:
            missing.append(site)
        elif targets == {(dest['path'], dest['line'])}:
            agreed += 1
        else:
            conflicts.append([site, sorted(targets), [dest['path'], dest['line']]])
    return {
        'commit': clang['commit'],
        'errors': clang['errors'],
        'clang_calls': len(clang['edges']),
        'clang_sites': len(found),
        'portable_sites': len(sites),
        'same_target': agreed,
        'conflicts': sorted(conflicts),
        'portable_only': sorted(missing),
        'clang_only': len(set(found) - sites),
    }


if __name__ == '__main__':
    print(json.dumps(compare(read(Path(sys.argv[1])), read(Path(sys.argv[2]))), indent=2))
