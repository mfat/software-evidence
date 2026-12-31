"""Small public projections of owner-supplied coverage.py JSON and SARIF 2.1.0."""

import re

from . import workflow_receipts
from .core import DIGEST, decode, require, sha


def _read(path):
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 64 * 1024**2,
        'Missing, linked or oversized review input',
    )
    return path.read_bytes()


def _lines(values):
    require(
        type(values) is list
        and all(type(i) is int and 0 < i < 2**31 for i in values)
        and len(values) == len(set(values)),
        'Invalid line evidence',
    )
    return sorted(values)


def _coverage(data, paths, features):
    version = data['meta']['version']
    require(re.fullmatch(r'[0-9][a-zA-Z0-9.+-]{0,39}', version), 'Invalid coverage version')
    files = {}
    for path, row in data['files'].items():
        if path not in paths:
            continue
        hit, miss = map(_lines, (row['executed_lines'], row['missing_lines']))
        require(not set(hit).intersection(miss), 'Contradictory line evidence')
        files[path] = {'hit': hit, 'miss': miss}
    require(files, 'No exact repository-relative coverage paths in scope')
    # Never export raw contexts. The same nonempty pytest run context must occur at every anchor.
    shared = []
    for feature in features:
        contexts = []
        for path, _, line, _ in feature['steps']:
            row = data['files'].get(path, {})
            labels = row.get('contexts', {}).get(str(line), [])
            require(
                type(labels) is list and all(isinstance(s, str) for s in labels),
                'Invalid contexts',
            )
            contexts.append(
                {s for s in labels if '::' in s and s.endswith('|run')}
                if line in files.get(path, {}).get('hit', [])
                else set()
            )
        shared.append(
            len(set.intersection(*contexts)) if data['meta'].get('show_contexts') is True else None
        )
    return {
        'version': version,
        'files': files,
        'unmatched': len(data['files']) - len(files),
        'shared': shared,
    }


def _token(value):
    require(
        isinstance(value, str) and re.fullmatch(r'[- ./:_A-Za-z0-9+]{1,120}', value),
        'Unsupported SARIF rule or tool identifier',
    )
    return value


def _sarif(data, paths):
    require(
        data['version'] == '2.1.0' and type(data['runs']) is list and data['runs'],
        'Expected SARIF 2.1.0',
    )
    rows, tools, omitted, suppressed = [], [], 0, 0
    for run in data['runs']:
        tool = _token(run['tool']['driver']['name'])
        tools.append(tool)
        for result in run.get('results', []):
            if result.get('suppressions'):
                suppressed += 1
            loc = (result.get('locations') or [{}])[0].get('physicalLocation', {})
            artifact = loc.get('artifactLocation', {})
            path, line = artifact.get('uri'), loc.get('region', {}).get('startLine')
            if (
                path not in paths
                or type(line) is not int
                or line < 1
                or not result.get('ruleId')
                or result.get('suppressions')
                or artifact.get('uriBaseId') not in (None, '%SRCROOT%')
            ):
                omitted += 1
                continue
            level = result.get('level', 'unspecified')
            require(
                level in ('note', 'warning', 'error', 'none', 'unspecified'),
                'Unknown SARIF level',
            )
            rows.append([tool, _token(result['ruleId']), level, path, line])
    return {'tools': tools, 'rows': rows, 'omitted': omitted, 'suppressed': suppressed}


def load(directory, report, profile, lengths):
    if directory is None:
        return {}
    require(
        directory.is_dir() and not directory.is_symlink(),
        'Missing review input directory',
    )
    p = report['project']
    path = directory / (p['id'] + '.json')
    if not path.exists() and not path.is_symlink():
        return {}
    binding = decode(_read(path))
    keys = binding.keys() - {'repo', 'commit'}
    require(
        keys
        and keys <= {'coverage', 'sarif', 'workflow', 'jobs'}
        and binding['repo'] == p['repo']
        and binding['commit'] == p['commit'],
        'Review inputs require this repository and commit',
    )
    paths = lengths.keys()
    result = {'binding': binding}
    for key in sorted(keys):
        raw = _read(directory / (p['id'] + '.' + key + '.json'))
        require(sha(raw) == binding[key], 'Review artifact hash mismatch')
        data = decode(raw)
        if key == 'workflow':
            result[key] = workflow_receipts.validate(data, p)
            continue
        if key == 'jobs':
            result[key] = _jobs(data, p, profile)
            continue
        result[key] = (
            _coverage(data, paths, profile.get('features', []))
            if key == 'coverage'
            else _sarif(data, paths)
        )
    return result


def validate(result, report, profile, lengths):
    if result == {}:
        return
    binding = result['binding']
    p = report['project']
    paths = lengths.keys()
    kinds = result.keys() - {'binding'}
    require(
        kinds
        and kinds <= {'coverage', 'sarif', 'workflow', 'jobs'}
        and binding.keys() == kinds | {'repo', 'commit'}
        and all(re.fullmatch(DIGEST, binding[k]) for k in kinds)
        and binding['repo'] == p['repo']
        and binding['commit'] == p['commit'],
        'Wrong artifact binding',
    )
    if 'workflow' in result:
        workflow_receipts.validate(result['workflow'], p)
    if 'jobs' in result:
        _jobs(result['jobs'], p, profile)
    if 'coverage' in result:
        data = result['coverage']
        require(
            data['files']
            and data['files'].keys() <= paths
            and len(data['shared']) == len(profile.get('features', []))
            and all(n is None or (type(n) is int and n >= 0) for n in data['shared']),
            'Invalid coverage projection',
        )
        for path, row in data['files'].items():
            require(
                _lines(row['hit']) == row['hit']
                and _lines(row['miss']) == row['miss']
                and not set(row['hit']).intersection(row['miss'])
                and max(row['hit'] + row['miss'], default=0) <= lengths.get(path, -1),
                'Bad coverage line set',
            )
    if 'sarif' in result:
        for tool, rule, level, path, line in result['sarif']['rows']:
            require(
                _token(tool)
                and _token(rule)
                and path in paths
                and type(line) is int
                and 0 < line <= lengths.get(path, -1),
                'Bad finding location',
            )


def _jobs(data, project, profile):
    require(
        set(data) == {'repo', 'commit', 'runs'}
        and data['repo'] == project['repo']
        and data['commit'] == project['commit']
        and type(data['runs']) is list,
        'Invalid job identity',
    )
    for row in data['runs']:
        require(
            set(row) == {'kind', 'tool', 'version', 'status', 'digest', 'scope', 'feature'}
            and row['kind'] in ('test', 'dependencies', 'scanner')
            and _token(row['tool'])
            and _token(row['version'])
            and row['status']
            in (
                ('passed', 'failed', 'skipped', 'partial', 'unavailable')
                if row['kind'] == 'test'
                else ('partial', 'unavailable', 'completed-empty', 'completed-results')
            )
            and all(re.fullmatch(DIGEST, row[k]) for k in ('digest', 'scope'))
            and (
                row['feature'] is None
                or (
                    row['kind'] == 'test'
                    and type(row['feature']) is int
                    and 0 <= row['feature'] < len(profile.get('features', []))
                )
            ),
            'Bad external job record',
        )
    return data
