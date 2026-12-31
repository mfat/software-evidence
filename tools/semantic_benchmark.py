"""Score supplied exact call-site cases for pinned releases. None = no internal target."""

import json
import sys
from pathlib import Path


def measure(site, labels=Path('data/benchmarks/calls.json')):
    spec = json.loads(labels.read_bytes())
    result = {}
    for project, files in spec['cases'].items():
        if not project or Path(project).name != project or project in ('.', '..'):
            raise ValueError('Invalid project')
        doc = json.loads((site / project / 'report.json').read_bytes())
        pin = {'commit': spec['pins'][project]}
        if doc['release']['commit'] != pin['commit']:
            raise ValueError('Wrong release')
        review = doc['review']
        fns = review['functions']
        answers = []
        for path, rows in files.items():
            for line, name, want in rows:
                matches = [
                    idx
                    for f in fns
                    if f['path'] == path
                    for l, s, idx in f['calls']
                    if (l, s) == (line, name)
                ]
                if len(matches) != 1:
                    raise ValueError((path, line, name, matches))
                idx = matches[0]
                got = None if idx is None else Path(fns[idx]['path']).name + ':' + fns[idx]['name']
                answers.append([path, line, name, want, got])
        good = sum(w == g and w is not None for *_, w, g in answers)
        linked = sum(g is not None for *_, w, g in answers)
        positive = sum(w is not None for *_, w, g in answers)
        graph = review['graph']
        result[project] = {
            'commit': pin['commit'],
            'correct': sum(w == g for *_, w, g in answers),
            'true_links': good,
            'links': linked,
            'expected_links': positive,
            'precision': good / linked if linked else None,
            'recall': good / positive if positive else None,
            'operations': len(graph['effects']),
            'attributed': sum(map(bool, graph['reverse'])),
            'sites': answers,
        }
    return result


if __name__ == '__main__':
    print(json.dumps(measure(*map(Path, sys.argv[1:])), indent=2))
