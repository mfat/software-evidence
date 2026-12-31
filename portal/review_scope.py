"""Path heuristics, never a claim of authorship or a reason to discard a site."""

import re
from collections import Counter

FIRST = 'first-party candidate'


def classify(path):
    *dirs, base = path.casefold().split('/')
    parts = set(dirs)
    if parts & {
        'vendor',
        'vendors',
        'vendored',
        '_vendor',
        'third_party',
        'third-party',
        'thirdparty',
        'deps',
        'external',
        'node_modules',
    } or any(re.fullmatch(r'[\w.-]+-v?\d+\.\d+(?:\.\d+)*', d) for d in dirs):
        return 'dependency candidate'
    if parts & {'example', 'examples', 'sample', 'samples', 'demo', 'demos', 'tutorials', 'docs'}:
        return 'example'
    if parts & {'tests', 'test', '__tests__', 'fixtures', 'testing'} or re.search(
        r'(^tests?[._-]|^spec[._-]|[._-](test|spec)\.)', base
    ):
        return 'test'
    if re.fullmatch(
        r'(?:\.(?:eslint|prettier|babel|stylelint)rc|(?:eslint|prettier|babel|jest|vitest|webpack|rollup|vite|postcss|tailwind|playwright)\.config|gulpfile|gruntfile|noxfile|conftest)\.(?:[cm]?[jt]s|py)',
        base,
    ):
        return 'utility'
    if parts & {
        'tools',
        'scripts',
        'bench',
        'benchmark',
        'benchmarks',
        'utilities',
        'utils',
        'contrib',
    } or base in ('setup.py', 'benchmark.c', 'bench.c'):
        return 'utility'
    if parts & {'build', 'dist', 'generated'} or base.endswith(('.min.js', '.generated.ts', '_pb2.py')):
        return 'generated candidate'
    return FIRST


def summary(files, fn, entries, effects, forward):
    groups = {path: classify(path) for path in files}
    counts = Counter(groups.values())
    ops = Counter(groups[e[1]] for e in effects)
    first = []
    for i, row in enumerate(forward):
        if classify(entries[i][1]) != FIRST:
            continue
        for k, path in row['hits']:
            if groups[effects[k][1]] == FIRST and all(groups[fn[j]['path']] == FIRST for j in path):
                first.append([i, k])
    return {'files': groups, 'counts': {g: [counts[g], ops[g]] for g in sorted(counts)}, 'first': first}
