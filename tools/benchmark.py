"""Registry-independent source benchmark over verified review sites."""

import argparse
import hashlib
import itertools
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from portal import projects
from portal.core import read, require

from .check_discovery import summary


def project_ids(*sites):
    groups = [{p.parent.name for p in Path(site).glob('*/report.json')} for site in sites]
    require(
        groups and groups[0] and all(g == groups[0] for g in groups), 'Missing or mismatched projects'
    )
    return sorted(groups[0])


def rank(row):
    return hashlib.sha256(
        json.dumps(row[:4], ensure_ascii=True, separators=(',', ':')).encode()
    ).digest()


def samples(report, count):
    review = report['review']
    graph = review['graph']
    fns = review['functions']

    def ref(i):
        f = fns[i]
        return [f['path'], f['line'], f['name']]

    links = []
    for i, fn in enumerate(fns):
        for j, (line, name, k) in enumerate(fn['calls']):
            if k is not None:
                links.append([fn['path'], line, name, j, ref(k), i])
    witnesses = {}
    for j, flow in enumerate(graph['forward']):
        for i, chain in flow['hits']:
            candidate = (len(chain), j, chain)
            witnesses[i] = min(candidate, witnesses.get(i, candidate))
    paths = []
    for i, (_, j, chain) in witnesses.items():
        path, line, name = graph['effects'][i][1:4]
        edges = []
        for a, b in itertools.pairwise(chain):
            edges.append(next(l for l, n, k in fns[a]['calls'] if k == b))
        paths.append([path, line, name, i, graph['entries'][j][:4], list(map(ref, chain)), edges])
    return {'links': sorted(links, key=rank)[:count], 'paths': sorted(paths, key=rank)[:count]}


def operations(report):
    graph = report['review']['graph']
    seen = Counter()
    values = {}
    for row, hits in zip(graph['effects'], graph['reverse'], strict=True):
        key = tuple(row[1:5])
        values[key + (seen[key],)] = bool(hits)
        seen[key] += 1
    return values


def compare(before, after):
    require(
        before['project'] == after['project']
        and before['release']['commit'] == after['release']['commit'],
        'Pin or source roots differ',
    )
    a, b = operations(before), operations(after)
    same = a.keys() & b.keys()
    return {
        'common': len(same),
        'gained': sum(not a[k] and b[k] for k in same),
        'lost': sum(a[k] and not b[k] for k in same),
        'removed': len(a) - len(same),
        'removed_attributed': sum(a[k] for k in a.keys() - same),
        'added': len(b) - len(same),
        'added_attributed': sum(b[k] for k in b.keys() - same),
    }


def measure(site, baseline=None, count=5):
    result = {}
    for name in project_ids(site, *([baseline] if baseline else [])):
        path = site / name / 'report.json'
        report = read(path)
        graph = report['review']['graph']
        data = summary(path)
        data.update(
            repo=report['project']['repo'],
            tag=report['project']['tag'],
            files=report['release']['counts']['files'],
            skipped=report['release']['counts']['skipped'],
            frameworks=sorted(graph.get('frameworks', {})),
            wrappers=len(graph.get('wrappers', [])),
            sample=samples(report, count),
        )
        if baseline:
            data['change'] = compare(read(baseline / name / 'report.json'), report)
        result[name] = data
    return result


def build(registry, clones, site):
    args = ['--registry', str(registry)]
    for name in sorted(projects.registry(registry)):
        args += ['--git', f'{name}={clones / name}']
    for command in [['build', '--out', str(site)], ['check', '--site', str(site), '--replay']]:
        subprocess.run(
            [sys.executable, '-m', 'portal', 'projects', *command, *args], stdout=sys.stderr, check=True
        )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--registry', type=Path)
    parser.add_argument('--clones', type=Path)
    parser.add_argument('--sample', type=int, default=5)
    opts = parser.parse_args()
    if bool(opts.clones) != bool(opts.registry) or opts.sample < 0:
        parser.error('Pair --registry with --clones and supply a nonnegative sample size')
    if opts.registry:
        build(opts.registry, opts.clones, opts.site)
    print(json.dumps(measure(opts.site, opts.baseline, opts.sample), indent=2))
