"""Review policy and source-derived answers, separate from execution results."""

import re
from collections import defaultdict

from . import review_artifacts, review_graph, review_scan
from .core import DATA, OID, encode, read, require

SCHEMA = 'software-evidence/review/3'
SHELLS = {
    'os.system',
    'os.popen',
    'asyncio.create_subprocess_shell',
    'subprocess.getoutput',
    'subprocess.getstatusoutput',
    'system',
    'popen',
    '_popen',
}


def profiles(pins, registry, directory):
    bundled = directory is None
    if bundled:
        if registry.resolve() != (DATA / 'projects').resolve():
            return {}
        directory = DATA / 'reviews'
        if not directory.exists():
            return {}
    require(directory.is_dir() and not directory.is_symlink(), 'Missing review profiles')
    result = {}
    for file in sorted(directory.glob('*.json')):
        # Forks may replace the sample registry while keeping the example profiles.
        if bundled and file.stem not in pins:
            continue
        require(
            file.stem in pins
            and file.is_file()
            and not file.is_symlink()
            and file.stat().st_size <= 512 * 1024,
            'Unexpected review profile',
        )
        spec = read(file)
        _profile(spec, pins[file.stem])
        result[file.stem] = spec
    require(bundled or result, 'No review profiles found')
    return result


def _text(value):
    return isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= 600


def _profile(spec, p):
    require(
        spec.keys() == {'repo', 'commit', 'goal', 'features', 'decisions'}
        and _text(spec['goal'])
        and spec['repo'] == p['repo']
        and spec['commit'] == p['commit']
        and type(spec['features']) is list
        and type(spec['decisions']) is list,
        'Review profile needs this exact repository, commit, goal, features and decisions',
    )
    for f in spec['features']:
        require(
            f.keys() - {'event_refs'} == {'title', 'criteria', 'steps'}
            and type(f.get('event_refs', {})) is dict
            and all(type(k) is str and _text(v) for k, v in f.get('event_refs', {}).items())
            and _text(f['title'])
            and type(f['criteria']) is list
            and f['criteria']
            and all(map(_text, f['criteria']))
            and type(f['steps']) is list
            and f['steps'],
            'Missing acceptance criteria or steps',
        )
        for path, name, line, detail in f['steps']:
            require(
                all(map(_text, (path, name, detail))) and type(line) is int and line > 0,
                'Invalid review step',
            )
    for d in spec['decisions']:
        require(
            d.keys() == {'title', 'scope', 'mode', 'symbol'}
            and all(map(_text, d.values()))
            and d['mode'] in ('require', 'forbid')
            and d['symbol'] != 'dynamic',
            'Expected a require or forbid rule for one call spelling',
        )


def _derive(report, index, profile):
    release = report['release']
    definitions, calls = defaultdict(list), defaultdict(set)
    for i, fn in enumerate(index['functions']):
        definitions[fn['path'], fn['name']].append(i)
        for line, name, _ in fn['calls']:
            calls[name].add((fn['path'], line))
    routes = []
    for feature in profile.get('features', []):
        route = []
        for path, name, line, _ in feature['steps']:
            ids = [
                i
                for i in definitions[path, name]
                if index['functions'][i]['line'] <= line <= index['functions'][i]['end']
            ]
            require(
                len(ids) == 1,
                'A review step needs a unique definition containing its line',
            )
            route.append(ids[0])
        routes.append(route)
    findings = []
    areas = defaultdict(list)
    for i, row in enumerate(release['calls']):
        areas[row['category']].append(i)
        calls[row['symbol']].add((row['path'], row['line']))
        if (row['observation'] or {}).get('id') == 'py.process.shell-on':
            findings.append({'rule': 'shell-on', 'call': i})
        elif row['symbol'] in SHELLS:
            findings.append({'rule': 'command-string', 'call': i})
    decisions = []
    for d in profile.get('decisions', []):
        scope = d['scope']
        files = [
            f
            for f in release['files']
            if scope == '.' or f['path'] == scope or f['path'].startswith(scope + '/')
        ]
        paths = {f['path'] for f in files if not f['skip'] and not review_scan._extra(f['path'])}
        matches = [list(hit) for hit in sorted(calls[d['symbol']]) if hit[0] in paths]
        if not paths or len(paths) != len(files) or paths.intersection(index['skipped']):
            status = 'Incomplete'
        else:
            status = 'Match' if matches else 'No match'
        if d['mode'] == 'forbid' and matches:
            status = 'Conflict'
        if d['mode'] == 'require' and status == 'No match':
            status = 'Required call missing'
        decisions.append({'status': status, 'hits': matches, 'files': len(paths)})
    # A binding needs its own anchor. A different button using the same handler can still be missing.
    anchors = defaultdict(list)
    for i, event in enumerate(index['events']):
        anchors[event['path'], event['line']].append(i)
    mapped, legacy, ambiguous = set(), set(), set()
    for feature in profile.get('features', []):
        refs = feature.get('event_refs')
        if refs is not None:
            require(
                refs.keys() <= {str(i) for i in range(len(feature['steps']))},
                'Unknown event step',
            )
        for step, (path, _, line, _) in enumerate(feature['steps']):
            choices = anchors[path, line]
            if refs is not None:
                if str(step) in refs:
                    hits = [i for i in choices if index['events'][i]['id'] == refs[str(step)]]
                    require(len(hits) == 1, 'Stale or mismatched event reference')
                    mapped.update(hits)
            elif len(choices) == 1:
                legacy.update(choices)
                mapped.update(choices)
            else:
                ambiguous.update(choices)
    unassigned = sorted(set(range(len(index['events']))) - mapped)
    return {
        'graph': review_graph.build(report, index, profile, routes),
        'areas': dict(areas),
        'findings': findings,
        'decisions': decisions,
        'routes': routes,
        'unassigned': unassigned,
        'legacy': sorted(legacy),
        'ambiguous': sorted(ambiguous - mapped),
    }


def collect(root, report, profile, directory=None):
    index = review_scan.scan(root, report)
    artifacts = review_artifacts.load(directory, report, profile, index['lengths'])
    return dict(
        schema=SCHEMA,
        profile=profile,
        artifacts=artifacts,
        **index,
        **_derive(report, index, profile),
    )


def validate(report, index):
    require(
        index['schema'] == SCHEMA
        and index.keys()
        == {
            'schema',
            'facts',
            'graph',
            'profile',
            'functions',
            'events',
            'tests',
            'references',
            'markers',
            'duplicates',
            'skipped',
            'manifests',
            'artifacts',
            'areas',
            'findings',
            'decisions',
            'routes',
            'unassigned',
            'legacy',
            'ambiguous',
            'test_changes',
            'lengths',
        },
        'Unexpected review fields',
    )
    profile = index['profile']
    if profile != {}:
        _profile(profile, report['project'])
    paths = {f['path'] for f in report['release']['files'] if not f['skip']}
    lengths = index['lengths']
    require(
        lengths.keys() <= paths and all(type(n) is int and n >= 0 for n in lengths.values()),
        'Invalid review source lengths',
    )
    review_artifacts.validate(index['artifacts'], report, profile, lengths)
    functions, tests = index['functions'], index['tests']

    def valid(i, rows):
        return type(i) is int and 0 <= i < len(rows)

    def target(i, path):
        return i is None or (
            valid(i, functions)
            and (
                functions[i]['path'] == path
                or (
                    path.endswith('.py')
                    and functions[i]['path'].endswith('.py')
                    and '.' not in functions[i]['name']
                )
            )
        )

    def span_ok(path, line, span):
        if span is None:
            return path.endswith(('.c', '.h'))
        return (
            type(span) is list
            and len(span) == 3
            and all(type(x) is int for x in span)
            and span[0] >= 0
            and line <= span[1] <= lengths[path]
            and span[2] > (span[0] if line == span[1] else 0)
        )

    changes = index['test_changes']
    require(
        changes.keys() == {'added', 'removed', 'modified'}
        and all(
            items == sorted(set(items))
            and all(
                review_scan._extra(path)
                and all(part not in ('', '.', '..') for part in path.split('/'))
                for path in items
            )
            for items in changes.values()
        ),
        'Invalid test file changes',
    )
    for row in tests + index['manifests']:
        require(
            re.fullmatch(OID, row['blob'])
            and review_scan._extra(row['path'])
            and all(part not in ('', '.', '..') for part in row['path'].split('/')),
            'Bad review file',
        )
    for fn in functions:
        require(
            fn['path'] in paths
            and type(fn['line']) is type(fn['end']) is int
            and 0 < fn['line'] <= fn['end'] <= lengths[fn['path']]
            and isinstance(fn['name'], str)
            and len(fn['columns']) == len(fn['spans']) == len(fn['calls'])
            and all(
                (c is None and span is None) or (type(c) is int and span and 1 <= c <= span[0] + 1)
                for c, span in zip(fn['columns'], fn['spans'])
            )
            and all(span_ok(fn['path'], call[0], span) for call, span in zip(fn['calls'], fn['spans']))
            and all(
                type(line) is int
                and fn['line'] <= line <= fn['end']
                and isinstance(name, str)
                and target(i, fn['path'])
                for line, name, i in fn['calls']
            ),
            'Invalid review definition',
        )
    seen = set()
    for ev in index['events']:
        require(
            ev['id'] == review_scan.event_id(report['release']['commit'], ev) and ev['id'] not in seen,
            'Invalid event identity',
        )
        seen.add(ev['id'])
        require(
            ev['path'] in paths
            and type(ev['line']) is int
            and 0 < ev['line'] <= lengths[ev['path']]
            and span_ok(ev['path'], ev['line'], ev['span'])
            and ev['signal'] in review_scan.EVENTS | {'action'}
            and target(ev['target'], ev['path']),
            'Invalid UI binding',
        )
    for refs in index['references'].values():
        require(
            all(
                valid(i, tests) and type(line) is int and line > 0 and type(skip) is bool
                for i, line, _, skip in refs
            ),
            'Invalid test reference',
        )
    require(
        all(valid(i, tests) and type(line) is int and line > 0 for i, line, _ in index['markers'])
        and all(
            len(group) > 1 and all(valid(i, functions) for i in group) for group in index['duplicates']
        ),
        'Invalid review group',
    )
    for key, result in _derive(report, index, profile).items():
        require(encode(index[key]) == encode(result), 'Inconsistent review summary')
    return index


def check_inputs(reports, trusted, directory):
    imported = {}
    for key, report in reports.items():
        index = report.get('review', {})
        if trusted:
            require(
                index.get('profile') == trusted.get(key, {}),
                'Report differs from trusted review criteria',
            )
        supplied = review_artifacts.load(
            directory, report, index.get('profile', {}), index.get('lengths', {})
        )
        require(
            index.get('artifacts', {}) == supplied,
            'Supply the original review artifacts for this site',
        )
        if supplied:
            imported[key] = supplied['binding']
    require(directory is None or imported, 'No matching review artifacts')
    return imported
