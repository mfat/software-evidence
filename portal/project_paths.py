"""One optional cross-file operand question per release, using the shared tracer."""
import ast
from pathlib import Path
import re
from urllib.parse import quote

from . import inventory_git, project_identity as identity, projects, py_paths
from .core import DIGEST, decode, encode, read, require

SCHEMA = 'software-evidence/project-path/1'
LIMITS = ('The trace ends at the selected argument. It follows explicit Python names and assumes '
          'imports resolve as written. It does not run package setup, predict which branches run, '
          'or show whether the operation executes, succeeds or discloses data. Other uses are outside this answer.')


def _selection(pin, item):
    require(type(item) is dict and set(item) == {'project', 'commit', 'root', 'question', 'query'}
            and item['project'] == pin['id'] and item['commit'] == pin['commit'],
            'Path selection must name the registered release')
    root = item['root']
    require(isinstance(root, str) and root.isprintable() and '\\' not in root
            and (root == '.' or all(x not in ('', '.', '..') for x in root.split('/'))),
            'Expected a relative Python import root')
    require(isinstance(item['question'], str) and 1 <= len(item['question']) <= 240
            and item['question'].isprintable(), 'Expected a short path question')
    q = item['query']
    require(type(q) is dict and set(q) == {'source', 'use', 'argument'}
            and type(q['argument']) is int and q['argument'] >= 0, 'Invalid path query')
    for point in (q['source'], q['use']):
        require(type(point) is list and len(point) == 4 and isinstance(point[0], str)
                and point[0].endswith('.py') and all(type(n) is int and n > 0 for n in point[1:3])
                and isinstance(point[3], str), 'Bad endpoint coordinates')
    require(re.fullmatch(r'\w+(?:: *\w+)?', q['source'][3])
            and all(part.isidentifier() for part in q['use'][3].split('.')),
            'Only simple public names can appear in the selection')
    return '' if root == '.' else root + '/'


def selections(pins, directory):
    if directory is None:
        return {}
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), 'Missing path selections')
    items = {}
    for path in sorted(directory.glob('*.json')):
        require(path.stem in pins and path.is_file() and not path.is_symlink()
                and path.stat().st_size <= 8192, 'Unregistered or invalid path selection')
        item = read(path)
        _selection(pins[path.stem], item)
        items[path.stem] = item
    require(items, 'No path selections')
    return items


def _dependencies(release, branch, dependencies):
    before = {f['path']: f for f in release['files']}
    after = {f['path']: f for f in branch['files']}
    rows = []
    for path in sorted(dependencies):
        require(path in before and not before[path]['skip'], 'Missing release dependency')
        digest = before[path]['sha256']
        other = after.get(path)
        if other is None:
            status = 'removed'
        elif other['skip']:
            status = 'unavailable'
        else:
            status = 'unchanged' if digest == other['sha256'] else 'modified'
        rows.append(dict(path=path, sha256=digest, branch_sha256=other and other['sha256'], status=status))
    return rows


def _review(rows, snapshot):
    for row in rows:
        old, new = row['sha256'], row['branch_sha256']
        require(set(row) == {'path', 'sha256', 'branch_sha256', 'status'}
                and re.fullmatch(DIGEST, old) and (new is None or re.fullmatch(DIGEST, new)),
                'Invalid dependency hash')
        status = row['status']
        if status == 'removed':
            require(new is None, 'Removed dependency has a branch hash')
        elif status != 'unavailable':
            require(new and status == ('unchanged' if old == new else 'modified'),
                    'Inconsistent dependency status')
    state = 'unchanged' if all(r['status'] == 'unchanged' for r in rows) else 'review_required'
    return dict(branch=snapshot['branch'], commit=snapshot['commit'], state=state)


def _assemble(report, selection, steps, operation, modules, *, rows=None):
    p, snapshot = report['project'], report['snapshot']
    prefix = _selection(p, selection)
    q = selection['query']
    require(type(modules) is list and modules == sorted(set(modules)) and len(modules) >= 2
            and all(m.startswith(prefix) and m.endswith('.py') and projects._include(m, p['roots'])
                    and not {'', '.', '..'} & set(m.split('/')) for m in modules),
            'Invalid cross-file scope')
    dependencies = set(modules)
    for file in modules:
        package = file[len(prefix):].split('/')[:-1]
        for i in range(1, len(package) + 1):
            dependencies.add(prefix + '/'.join(package[:i]) + '/__init__.py')
    if rows is None:
        rows = _dependencies(report['release'], report['branch'], dependencies)
    require([row['path'] for row in rows] == sorted(dependencies), 'Incomplete dependency list')
    review = _review(rows, snapshot)
    require(type(steps) is list and 4 <= len(steps) <= 8192 and steps[0]['role'] == 'parameter'
            and steps[-1]['role'] == 'use' and len({s['path'] for s in steps}) >= 2
            and any(s['role'] == 'argument' for s in steps), 'Incomplete cross-file path')
    for node in [*steps, operation]:
        base = {'name', 'function', 'line', 'column', 'path', 'url'}
        require(node['path'] in modules and node['function'].isidentifier()
                and all(type(node[k]) is int and node[k] > 0 for k in ('line', 'column'))
                and node['url'] == _link(p, node['path'], node['line']), 'Invalid source citation')
        if node is operation:
            require(set(node) == base | {'argument'} and node['name'] in py_paths.ENDPOINTS
                    and type(node['argument']) is int and node['argument'] == q['argument'],
                    'Unexpected operation')
        else:
            require(set(node) == base | {'role'} and node['name'].isidentifier()
                    and node['role'] in ('parameter', 'argument', 'assign', 'return', 'use'),
                    'Unsupported public step')
    for node, point in ((steps[0], q['source']), (operation, q['use'])):
        require([node['path'], node['line'], node['column']] == [prefix + point[0], *point[1:3]],
                'Question or citation changed')
    require(steps[0]['name'] == q['source'][3].split(':')[0]
            and all(steps[-1][k] == operation[k] for k in ('path', 'function')),
            'Mismatched operand')
    key = p['id']
    return dict(schema=SCHEMA, project=p, snapshot=snapshot, selection=selection,
                question=selection['question'], result='reaches', runtime='not_run', argument_index_base=0,
                steps=steps, operation=operation, modules=modules, dependencies=rows,
                review=review, limits=LIMITS,
                replay=f'python3 -B -m portal projects verify-path --project {key} --git ../{key} --report path.json',
                **{k:report[k] for k in ('generator','scanner','environment','origin','observed_at','verification')})


def _link(pin, path, line):
    return f"https://github.com/{pin['repo']}/blob/{pin['commit']}/{quote(path)}#L{line}"


def collect(directory, report, selection):
    p = report['project']
    prefix = _selection(p, selection)
    files = {}
    for name, _, raw, skipped in inventory_git.selected_files(
            directory, p['commit'], () if p['roots'] == ['.'] else p['roots'],
            lambda f: f.startswith(prefix) and f.endswith('.py') and projects._include(f, p['roots'])):
        require(not skipped, 'Incomplete Python import root')
        files[name[len(prefix):]] = raw
    query = selection['query']
    answer, scan = py_paths.analyze(files, query)
    require(answer['result'] == 'reaches', 'Selected cross-file route did not reproduce')

    def point(file, line, column, name, **extra):
        functions = [f for f in scan.modules[file].body
                     if isinstance(f, ast.FunctionDef) and f.lineno <= line <= f.end_lineno]
        require(len(functions) == 1, 'Cannot assign source point to one function')
        path = prefix + file
        return dict(path=path, line=line, column=column, function=functions[0].name,
                    url=_link(p, path, line), name=name, **extra)

    steps = []
    for role, file, line, column, text in answer['path']:
        if role == 'parameter':
            text = text.split(':')[0]
        elif role == 'return':
            text = text.removeprefix('return ').strip()
        steps.append(point(file, line, column, text, role=role))
    operation = point(*query['use'][:3], scan.operation, argument=query['argument'])
    modules = sorted(prefix + f for f in scan.modules)
    return _assemble(report, selection, steps, operation, modules)


def validate(report, record):
    rebuilt = _assemble(report, record['selection'], record['steps'], record['operation'], record['modules'])
    require(encode(rebuilt) == encode(record), 'Inconsistent path or dependency comparison')
    return rebuilt


def verify(args, checks):
    pins = projects.registry(args.registry)
    pin = pins[args.project]
    selected = selections(pins, args.paths)[args.project]
    raw = args.report.read_bytes()
    checks.digest(raw)
    saved = decode(raw)
    require(encode(saved) == raw and saved['schema'] == SCHEMA and saved['selection'] == selected
            and saved['project'] == pin, 'Wrong project or path question')
    snapshot = projects._snapshot(pin, saved['snapshot'])
    meta = identity.metadata(saved['origin'], snapshot['checked_at'], environment=saved['environment'])
    identity_fields = dict(meta, project=pin, snapshot=snapshot)
    expected = _assemble(identity_fields, selected, saved['steps'], saved['operation'],
                         saved['modules'], rows=saved['dependencies'])
    require(encode(expected) == raw, 'Inconsistent path or observation')
    checks.bind(saved, registry=pin)
    actual = projects.collect(pin, snapshot, args.git, origin=saved['origin'], selection=selected)
    record = actual['source_path']
    if encode(record) != raw:
        checks.states['source_replay'] = 'mismatch'
        checks.error = 'Path differs from Git'
        raise ValueError('Path differs from Git')
    checks.states['source_replay'] = 'match'
    fields = ('question', 'result', 'steps', 'operation', 'argument_index_base',
              'limits', 'runtime', 'review', 'dependencies')
    return {k: record[k] for k in fields}
