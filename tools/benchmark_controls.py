"""Frozen v1 screen sample. Read Git blobs only, never import an application."""

import json
import re
import subprocess
import sys
from pathlib import Path

from portal import review_scan


def measure(root, labels=Path('data/benchmarks/registrations.json')):
    spec = json.loads(labels.read_bytes())
    for framework, split, project, path, expected in spec['screens']:
        commit = spec['pins'][project]
        if not re.fullmatch('[a-z][a-z0-9-]*', project) or not re.fullmatch('[a-f0-9]{40}', commit):
            raise ValueError('Invalid registration fixture')
        raw = subprocess.check_output(
            ['git', '-C', root / project, 'cat-file', 'blob', commit + ':' + path]
        )
        functions, events = [], []
        review_scan._link(functions, events, 0, review_scan._parse(path, raw))
        remaining = {int(k): v for k, v in expected.items()}
        result = {
            'framework': framework,
            'split': split,
            'path': path,
            'commit': commit,
            'expected': len(expected),
            'correct': [],
            'extra': [],
            'wrong': [],
            'unresolved': [],
        }
        for event in events:
            line, target = event['line'], event['target']
            if line not in remaining:
                result['extra'].append(line)
                continue
            name = remaining.pop(line)
            key = (
                'unresolved'
                if target is None
                else ('correct' if name == functions[target]['name'] else 'wrong')
            )
            result[key].append(line)
        yield dict(result, missed=sorted(remaining))


if __name__ == '__main__':
    print(json.dumps(list(measure(*map(Path, sys.argv[1:]))), indent=2))
