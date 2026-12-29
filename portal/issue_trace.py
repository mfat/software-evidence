"""Check a public issue against an exact commit, a complete release prefix and cited lines.

Only read Git objects. Never check out, import or run project files. Public summaries
and the selection of relevant lines are editorial inputs, not measured outcomes.
"""
import ast
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import quote

from . import inventory_git as git, project_identity, projects
from .core import DIGEST, encode, require, sha

SCHEMA = 'software-evidence/issue-trace/1'


def _keys(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()), 'Unexpected issue trace fields')


def _positive(value):
    require(type(value) is int and 0 < value < 10**18, 'Expected a positive integer')
    return value


def _path(value):
    require(type(value) is str and value.isprintable() and len(value) <= 255
            and ':' not in value and '\\' not in value
            and all(part not in ('', '.', '..') for part in value.split('/')), 'Invalid source path')
    return value


def _range(ref):
    _path(ref['path'])
    lines = ref['lines']
    require(type(lines) is list and len(lines) == 2
            and 0 <= _positive(lines[1]) - _positive(lines[0]) < 500, 'Invalid source range')


def _validate(spec):
    _keys(spec, 'repo question component issue summary fix change through before edits regression dependencies')
    projects._repo(spec['repo'])
    projects._tag(spec['through'])
    git._oid(spec['fix'])
    _positive(spec['issue'])
    for key in ('question', 'component', 'summary', 'change'):
        value = spec[key]
        require(type(value) is str and value.isprintable() and value.strip() == value
                and 0 < len(value) <= 600, 'Expected a short public description')
    edits = spec['edits']
    require(type(edits) is list and 1 <= len(edits) <= 10, 'Select the changed source')
    for ref in [spec['before'], *edits]:
        _keys(ref, 'path lines')
        _range(ref)
    require(spec['before']['path'] in {r['path'] for r in edits}
            and len({encode(r) for r in edits}) == len(edits), 'Select corresponding source changes')
    test = spec['regression']
    if test is not None:
        _keys(test, 'path lines name')
        _range(test)
        require(re.fullmatch('[A-Za-z_][A-Za-z_0-9]{0,199}', test['name'])
                and test['path'].endswith('.py') and test['name'].startswith('test_')
                and test['path'] not in {r['path'] for r in edits}, 'Expected a separate named test')
    deps = spec['dependencies']
    require(type(deps) is list and len(deps) <= 30 and deps == sorted({_path(d) for d in deps}),
            'Use sorted unique dependency paths')


def _time(value):
    require(type(value) is str, 'Missing publication time')
    return project_identity.timestamp(value.removesuffix('Z') + '+00:00' if value.endswith('Z') else value)


def _metadata(spec, get):
    """Do not use issue state, tag spelling or commit dates to order releases."""
    repo, number = spec['repo'], spec['issue']
    projects._public(repo, get)
    issue = get(repo, f'issues/{number}')
    require('pull_request' not in issue and _positive(issue['number']) == number
            and issue['html_url'] == f'https://github.com/{repo}/issues/{number}', 'Wrong public issue')
    rows = []
    for page in range(1, 11):
        items = get(repo, f'releases?per_page=100&page={page}')
        require(type(items) is list and len(items) <= 100, 'Invalid GitHub release inventory')
        for r in items:
            require(type(r['draft']) is bool and type(r['prerelease']) is bool, 'Unknown release status')
            if not r['draft'] and not r['prerelease']:
                rows.append(dict(tag=projects._tag(r['tag_name']), id=_positive(r['id']),
                                 published_at=_time(r['published_at'])))
        if len(items) < 100:
            break
    else:
        raise ValueError('Incomplete release inventory')
    end, = [r['published_at'] for r in rows if r['tag'] == spec['through']]
    selected = sorted((r for r in rows if r['published_at'] <= end), key=lambda r: r['published_at'])
    return dict(issue_id=_positive(issue['id']), created_at=_time(issue['created_at']), releases=selected)


def _check_public(spec, public, observed_at):
    _keys(public, 'issue_id created_at releases')
    _positive(public['issue_id'])
    stamp = project_identity.timestamp(observed_at)
    rows = public['releases']
    require(type(rows) is list and 2 <= len(rows) < 1000, 'Need a preceding public release')
    for r in rows:
        _keys(r, 'tag id published_at')
        projects._tag(r['tag'])
        _positive(r['id'])
        project_identity.timestamp(r['published_at'])
    dates = [r['published_at'] for r in rows]
    require(rows[-1]['tag'] == spec['through'] and dates == sorted(set(dates))
            and project_identity.timestamp(public['created_at']) <= dates[-1] <= stamp
            and len({r['tag'] for r in rows}) == len({r['id'] for r in rows}) == len(rows),
            'Ambiguous, incomplete or out-of-order public history')


def _watched(spec):
    paths = {r['path'] for r in spec['edits']} | set(spec['dependencies'])
    if spec['regression']:
        paths.add(spec['regression']['path'])
    return sorted(paths)


def _test_definition(raw, name, lines):
    """A named Python test definition with an assertion still says nothing about execution."""
    try:
        tree = ast.parse(raw.decode('utf-8'))
    except (SyntaxError, UnicodeError, RecursionError):
        raise ValueError('Cannot parse the cited Python test') from None
    matches = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
               and node.name == name]
    require(len(matches) == 1 and [matches[0].lineno, matches[0].end_lineno] == lines
            and any(isinstance(node, ast.Assert) for node in ast.walk(matches[0])),
            'Expected the entire named Python test with an assertion')


def _prove(spec, root, public):
    root = Path(root).resolve(strict=True)

    def run(*args):
        return git._git(root, *args)

    require(run('rev-parse', '--is-shallow-repository').strip() == b'false', 'Use a complete Git clone')
    grafts = run('rev-parse', '--git-path', 'info/grafts').decode().strip()
    require(not (root / grafts).exists(), 'Use an unmodified Git graph')
    fix = spec['fix']
    git._commit(root, fix)
    require(int(run('cat-file', '-s', fix)) <= 1024 * 1024, 'Commit too large')
    header, _, message = run('cat-file', 'commit', fix).partition(b'\n\n')
    parents = re.findall(rb'^parent ([0-9a-f]{40})$', header, re.M)
    require(len(parents) == 1, 'Select a single-parent fix')
    parent = parents[0].decode()
    number = str(spec['issue']).encode()
    require(re.search(rb'(?im)(?:^|[ \t])(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?)\s+#'
                      + number + rb'(?=[.,;\s]|$)', message), 'Commit must name the local issue')
    # Walk all parents. A failed traversal must never count as a negative.
    versions = []
    for row in public['releases']:
        commit = projects.local_tag(root, row['tag'])
        contains = not run('rev-list', '--max-count=1', fix, '--not', commit)
        versions.append(dict(commit=commit, contains=contains))
    require([r['contains'] for r in versions] == [False] * (len(versions) - 1) + [True],
            'Requested release is not the first containing this commit')
    old, new = (r['commit'] for r in versions[-2:])
    require(not run('rev-list', '--max-count=1', old, '--not', parent),
            'Earlier release is outside this change history')

    cache = {}
    total = 0

    def file(commit, path):
        nonlocal total
        if (commit, path) not in cache:
            entries = git._selected_entries(root, commit, [path], lambda p: p == path)
            if not entries:
                return None, None
            total += entries[0][2]
            require(total <= git._MAX_BYTES, 'Too many source bytes')
            (_, blob, raw, reason), = git._read_batch(root, entries)
            require(not reason and raw and b'\x00' not in raw, 'Need a regular text file')
            cache[commit, path] = blob, raw
        return cache[commit, path]

    def span(commit, path, lines):
        blob, raw = file(commit, path)
        require(raw is not None, 'Missing cited file')
        first, last = lines
        text = raw.split(b'\n')
        block = b'\n'.join(text[first-1:last])
        require(last <= len(text) - int(not text[-1]) and block.strip(), 'Missing cited lines')
        require(locate(commit, path, block) == lines, 'Ambiguous citation')
        return dict(blob=blob, lines=lines, sha256=sha(block)), block

    def locate(commit, path, block):
        # Search at line boundaries so a substring or a second match is never silently accepted.
        raw = file(commit, path)[1]
        if raw is None:
            return None
        text = b'\n' + raw + b'\n'
        needle = b'\n' + block + b'\n'
        pos = text.find(needle)
        if pos < 0:
            return None
        require(text.find(needle, pos + 1) < 0, 'Ambiguous source citation')
        first = text.count(b'\n', 0, pos) + 1
        return [first, first + block.count(b'\n')]

    prior = spec['before']
    path = prior['path']
    before, block = span(old, path, prior['lines'])
    require(locate(parent, path, block) and not locate(fix, path, block) and not locate(new, path, block),
            'Previous source was not replaced by this change')

    def introduced(ref):
        path = ref['path']
        added, block = span(fix, path, ref['lines'])
        lines = locate(new, path, block)
        require(lines and not locate(parent, path, block) and not locate(old, path, block),
                'Cited addition missing from release or already present before fix')
        if 'name' in ref:
            _test_definition(file(fix, path)[1], ref['name'], ref['lines'])
            _test_definition(file(new, path)[1], ref['name'], lines)
        released, _ = span(new, path, lines)
        return dict(fix=added, release=released)

    edits = [introduced(ref) for ref in spec['edits']]
    test = introduced(spec['regression']) if spec['regression'] else None
    deps = {}
    for path in _watched(spec):
        hashes = [sha(raw) if (raw := file(c, path)[1]) is not None else None for c in (old, new)]
        require(any(hashes), 'Missing dependency in both releases')
        deps[path] = hashes
    return dict(parent=parent, versions=versions, before=before, changes=edits, regression=test, files=deps)


def capture(spec, root, get, observed_at=None):
    _validate(spec)
    public = _metadata(spec, get)
    stamp = observed_at or project_identity.now()
    _check_public(spec, public, stamp)
    proof = _prove(spec, root, public)
    return dict(schema=SCHEMA, observed_at=stamp, spec=spec, public=public, proof=proof)


def describe(record):
    """Validate frozen fields and derive every link, comparison and review from the pinned inputs."""
    _keys(record, 'schema observed_at spec public proof')
    require(record['schema'] == SCHEMA, 'Unknown issue trace schema')
    spec, public, proof = (record[k] for k in ('spec', 'public', 'proof'))
    _validate(spec)
    _check_public(spec, public, record['observed_at'])
    _keys(proof, 'parent versions before changes regression files')
    repo, fix = spec['repo'], spec['fix']
    base = 'https://github.com/' + repo
    rows = []
    for item, version in zip(public['releases'], proof['versions'], strict=True):
        _keys(version, 'commit contains')
        git._oid(version['commit'])
        require(version['contains'] is (item['tag'] == spec['through']), 'Unsupported release claim')
        rows.append(dict(**item, **version, url=base + '/releases/tag/' + quote(item['tag'], safe='')))
    old, new = (r['commit'] for r in rows[-2:])

    def anchor(ref, value, commit):
        _keys(value, 'blob lines sha256')
        git._oid(value['blob'])
        path = ref['path']
        _range(dict(path=path, lines=value['lines']))
        first, last = value['lines']
        require(re.fullmatch(DIGEST, value['sha256']) and (commit == new or value['lines'] == ref['lines']),
                'Invalid citation digest or range')
        url = f'{base}/blob/{commit}/{quote(path, safe="/")}#L{first}-L{last}'
        return dict(value, path=path, url=url)

    def addition(ref, value):
        _keys(value, 'fix release')
        a, b = anchor(ref, value['fix'], fix), anchor(ref, value['release'], new)
        require(a['lines'] == ref['lines'] and a['sha256'] == b['sha256']
                and a['lines'][1]-a['lines'][0] == b['lines'][1]-b['lines'][0], 'Changed lines at release')
        return dict(fix=a, release=b)

    changes = [addition(ref, pair) for ref, pair in zip(spec['edits'], proof['changes'], strict=True)]
    test = spec['regression']
    require((test is None) == (proof['regression'] is None), 'Invalid regression citation')
    if test:
        test = dict(addition(test, proof['regression']), name=test['name'], status='not_run')
    reviews = []
    require(type(proof['files']) is dict and sorted(proof['files']) == _watched(spec), 'Missing dependencies')
    for path in sorted(proof['files']):
        require(type(proof['files'][path]) is list, 'Invalid dependency comparison')
        a, b = proof['files'][path]
        require((a or b) and all(v is None or re.fullmatch(DIGEST, v) for v in (a, b)),
                'Invalid file hashes')
        if a != b:
            reviews.append(dict(state='open', dependency=path, before_sha256=a, after_sha256=b))
    number = spec['issue']
    return dict(repo=repo, question=spec['question'], component=spec['component'], observed_at=record['observed_at'],
                issue=dict(number=number, url=f'{base}/issues/{number}', summary=spec['summary']),
                fix=dict(commit=fix, parent=git._oid(proof['parent']), url=f'{base}/commit/{fix}', summary=spec['change']),
                releases=rows, before=anchor(spec['before'], proof['before'], old),
                changes=changes, regression=test, review=reviews)


def verify(record, root, get=None):
    trace = describe(record)
    spec, public = record['spec'], record['public']
    if get is not None:
        require(encode(public) == encode(_metadata(spec, get)), 'Public issue or release inventory changed')
    require(encode(_prove(spec, root, public)) == encode(record['proof']), 'Git evidence changed')
    return trace


def fetch_and_verify(record):
    """Fetch only the validated release tags into a fresh bare repo for hosted verification."""
    describe(record)
    spec = record['spec']
    public = _metadata(spec, projects._github)
    require(encode(public) == encode(record['public']), 'Public issue or release inventory changed')
    with TemporaryDirectory() as folder:
        root = Path(folder)
        git._git(root, 'init', '--quiet', '--bare', '--template=', '--object-format=sha1')
        refs = ['refs/tags/{0}:refs/tags/{0}'.format(row['tag']) for row in public['releases']]
        git._git(root, 'fetch', '--no-tags', '--no-recurse-submodules', '--no-write-fetch-head',
                 '--no-auto-maintenance', 'https://github.com/' + spec['repo'] + '.git', *refs, fetch=True)
        return verify(record, root)
