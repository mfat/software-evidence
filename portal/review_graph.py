"""Portable snapshot. Dense references index the existing review records."""

import itertools
from collections import defaultdict

from . import frameworks, review_scope, review_wrappers
from .core import encode, require, sha
from .review_components import suggest
from .review_flows import cycles, routes, walk
from .review_gaps import classify

SETTINGS = {'adapter': 'source-v9', 'depth': 16, 'nodes': 1024, 'witnesses': 50000}


def build(report, index, profile, authored):
    release = report['release']
    facts, fn = index['facts'], index['functions']
    scope = {row['path']: row['blob'] for row in release['files']}
    snapshot = sha(
        encode(
            [
                report['project']['repo'],
                release['commit'],
                report['project'].get('roots'),
                scope,
                SETTINGS,
            ]
        )
    )
    require(
        set(facts)
        == {
            'frameworks',
            'entries',
            'classes',
            'values',
            'guards',
            'extra',
            'imports',
            'control',
            'semantic',
        }
        and all(
            type(rows) is list and all(row and row[0] in scope for row in rows)
            for key, rows in facts.items()
            if key not in ('entries', 'semantic')
        ),
        'Unexpected graph facts',
    )
    meta = facts['semantic']

    def site(i, j):
        return type(i) is int and 0 <= i < len(fn) and type(j) is int and 0 <= j < len(fn[i]['calls'])

    require(
        all(
            site(i, j)
            and fn[i]['calls'][j][2] is not None
            and rule
            in {
                'super',
                'inherited',
                'literal method',
                'constructed receiver',
                'instance',
                'attribute',
                'constructor',
                'C header',
                'imported function',
                'helper parameter',
                'Jedi factory',
            }
            for i, j, rule in meta['edges']
        )
        and all(site(i, j) and fn[i]['calls'][j][2] is None for i, j in meta['external']),
        'Invalid semantic site',
    )
    for row, spec in zip(meta['ipc'], profile.get('ipc', [])):
        i, j, k, line = row
        require(
            site(i, j)
            and type(k) is int
            and 0 <= k < len(fn)
            and [fn[i]['path'], fn[i]['name'], fn[i]['calls'][j][0], fn[k]['path'], line, fn[k]['name']]
            == spec[:6],
            'Invalid IPC site',
        )
    external = {tuple(site) for site in meta['external']}
    ipc = {(a, b) for a, j, b, line in meta['ipc']}
    require(len(meta['ipc']) == len(profile.get('ipc', [])), 'Missing IPC contract')
    ids, adjacency, gaps = [], defaultdict(set), defaultdict(list)
    positions, byte_positions = defaultdict(list), defaultdict(list)
    entries = [
        [
            'registration',
            e['path'],
            e['line'],
            e['control'] + ' · ' + e['signal'],
            e['target'],
        ]
        for e in index['events']
    ] + facts['entries']
    for i, f in enumerate(fn):
        path = f['path']
        ids.append(
            sha(
                encode(
                    [
                        release['commit'],
                        scope[path],
                        path,
                        f['name'],
                        f['line'],
                        f['end'],
                        *([f['offset']] if 'offset' in f else []),
                    ]
                )
            )
        )
        if path.endswith('.c') and f['name'] == 'main':
            entries.append(['C main', path, f['line'], 'main', i])
        for j, ((line, name, to), span, col) in enumerate(
            zip(f['calls'], f['spans'], f['columns'], strict=True)
        ):
            if span:
                positions[path, line, col].append([i, j])
                byte_positions[path, line, span[0]].append([i, j])
            if to is None:
                if (i, j) not in external:
                    gaps[i].append(j)
            else:
                adjacency[i].add(to)
    for _, path, line, _, target in entries:
        require(
            (path in scope or any(m['path'] == path for m in index['manifests']))
            and type(line) is int
            and line > 0
            and (target is None or type(target) is int and 0 <= target < len(fn)),
            'Bad trigger',
        )
    effects, owners, known = [], [], set()
    values = {(p, l, c): [kind, steps, parent] for p, l, c, _, kind, steps, parent in facts['values']}

    categories = {(p, l, c): category for p, l, c, _, category in facts['extra']}

    def add(identity, path, line, name, category, matches):
        owner, site = matches[0] if len(matches) == 1 else (None, None)
        value = None
        if owner is not None:
            pos = (path, line, fn[owner]['spans'][site][0])
            category = categories.get(pos, category)
            target = fn[owner]['calls'][site][2]
            if (
                target is not None
                and path.endswith('.py')
                and category in ('file-write', 'file-read')
                and name.split('.')[-1]
                in (
                    'write_text',
                    'write_bytes',
                    'read_text',
                    'read_bytes',
                    'mkdir',
                    'unlink',
                    'rmdir',
                    'chmod',
                    'symlink_to',
                )
                and fn[target]['name'].split('.')[-1] == name.split('.')[-1]
            ):
                category = 'local method (effect unknown)'
            known.add(pos)
            value = values.get(pos)
        effects.append([identity, path, line, name, category, owner, site, value])
        owners.append(owner)

    for op in release['calls']:
        add(
            op['id'],
            op['path'],
            op['line'],
            op['symbol'],
            op['category'],
            positions[op['path'], op['line'], op['column']],
        )
    for path, line, col, name, category in facts['extra']:
        if (path, line, col) not in known:
            add(
                sha(encode([snapshot, path, line, col, name])),
                path,
                line,
                name,
                category,
                byte_positions[path, line, col],
            )
    excluded = meta.get('excluded', [])
    require(
        all(
            site(owner, j) and type(line) is int and line > 0 and owner in adjacency.get(caller, ())
            for caller, owner, j, line in excluded
        ),
        'Invalid branch restriction',
    )
    forward, reverse = routes(
        entries,
        adjacency,
        owners,
        gaps,
        SETTINGS['depth'],
        SETTINGS['nodes'],
        SETTINGS['witnesses'],
        excluded=excluded,
        fn=fn,
        sites=[e[6] for e in effects],
    )
    require(
        len(set(ids)) == len(ids) and len({row[0] for row in effects}) == len(effects),
        'Duplicate graph identity',
    )
    comparisons = []
    # A callback registration does not execute the handler. Keep its evidence
    # distinct from an ordinary call even when both share one function.
    bindings = {event['id']: event['target'] for event in index['events']}
    by_location = defaultdict(list)
    for event in index['events']:
        by_location[event['path'], event['line']].append(event['id'])
    for route, feature in zip(authored, profile.get('features', []), strict=True):
        steps = []
        for ordinal, (a, b) in enumerate(itertools.pairwise(route)):
            path, _, line, _ = feature['steps'][ordinal]
            candidates = by_location[path, line]
            refs = feature.get('event_refs')
            anchor = (
                refs.get(str(ordinal))
                if refs is not None
                else candidates[0]
                if len(candidates) == 1
                else None
            )
            if anchor and bindings.get(anchor) == b:
                steps.append('candidate callback binding')
                continue
            if (a, b) in ipc:
                steps.append('declared IPC contract, delivery unknown')
                continue
            paths, partial = walk(a, adjacency, SETTINGS['depth'], SETTINGS['nodes'])
            steps.append(
                'same definition'
                if a == b
                else 'candidate path'
                if b in paths
                else 'limit'
                if partial
                else 'no supporting path'
            )
        comparisons.append(steps)
    groups = {}

    def group(path):
        return path.rpartition('/')[0] or '(root)'

    for row in release['files']:
        name = group(row['path'])
        part = groups.setdefault(
            name,
            {
                'files': [],
                'skipped': [],
                'out': set(),
                'incoming': set(),
                'effects': [],
                'triggers': [],
                'shared': [],
            },
        )
        part['files'].append(row['path'])
        if row['skip'] or row['path'] in index['skipped']:
            part['skipped'].append(row['path'])
    incoming = defaultdict(set)
    for i, targets in adjacency.items():
        a = group(fn[i]['path'])
        for target in targets:
            b = group(fn[target]['path'])
            incoming[target].add(i)
            if a != b:
                groups[a]['out'].add(b)
                groups[b]['incoming'].add(a)
    for i, sources in incoming.items():
        if len(sources) >= 5:
            groups[group(fn[i]['path'])]['shared'].append([i, len(sources)])
    for i, effect in enumerate(effects):
        groups[group(effect[1])]['effects'].append(i)
    for i, entry in enumerate(entries):
        name = group(entry[1])
        if name in groups:
            groups[name]['triggers'].append(i)
    for part in groups.values():
        for key in ('out', 'incoming', 'shared'):
            part[key] = sorted(part[key])
    reasons = classify(fn, index['events'], entries, effects, reverse, external, excluded)
    return {
        'scope': review_scope.summary(scope, fn, entries, effects, forward),
        'frameworks': frameworks.summary(facts['frameworks'], index['manifests']),
        'wrappers': review_wrappers.discover(fn, effects),
        'reasons': reasons,
        'schema': 'source-graph/1',
        'snapshot': snapshot,
        'settings': SETTINGS,
        'ids': ids,
        'entries': entries,
        'effects': effects,
        'forward': forward,
        'reverse': reverse,
        'gaps': {str(i): v for i, v in gaps.items()},
        'cycles': cycles(adjacency),
        'suggestions': suggest(fn, adjacency, facts, scope),
        'components': groups,
        'transitions': comparisons,
    }
