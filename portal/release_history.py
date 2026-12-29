"""An append-only series for one portable question. Never run archived inputs."""
from pathlib import Path
import re

from . import behavior, behavior_agent, project_answer, project_identity as identity
from . import project_site, projects, release_page
from .core import DIGEST, decode, encode, inventory, read, require, sha, write_tree

SCHEMA = 'software-evidence/releases/1'
RECORD = 'software-evidence/publication/1'
MANIFEST = 'software-evidence/release-manifest/1'
DOCS = {'report', 'result', 'answer', 'plan'}


def _text(value):
    require(type(value) is str and value.isprintable() and 1 <= len(value) <= 600
            and value == value.strip(), 'Use a short public statement or reason')
    return value


def _payload(docs):
    """Check the cross-document bindings without replacing old generator identities."""
    require(type(docs) is dict and set(docs) == DOCS, 'Incomplete evidence')
    a, plan, result, report = (docs[k] for k in ('answer', 'plan', 'result', 'report'))
    p = projects.pin(a['project'])
    require(a['schema'] == project_answer.SCHEMA and report['schema'] == projects.SCHEMA
            and result['schema'] == behavior.SCHEMA and a['plan_schema'] == plan['schema'] == behavior.PLAN
            and p == plan['project'] == result['project'] == report['project']
            and a['plan_sha256'] == result['plan_sha256'] == sha(encode(plan))
            and a['image'] == result['image'] == plan['image'] and result['programs'] == plan['programs']
            and report['release']['commit'] == p['commit'], 'Evidence belongs to a different release or plan')
    identity.timestamp(a['observed_at'])
    identity.validate_origin(a['origin'])
    require(all(a[k] == result[k] == report[k] for k in ('origin', 'generator', 'scanner'))
            and all(a[k] == result[k] for k in ('environment', 'observed_at')),
            'Evidence belongs to a different measurement')
    require(len(plan['targets']) == len(result['results']), 'Incomplete measurement')
    found = []
    for target, group in zip(plan['targets'], result['results'], strict=True):
        cases = [dict(c) for c in group['cases']]
        outcomes = [c.pop('outcome') for c in cases]
        require(all(o in behavior.STATES.values() for o in outcomes)
                and encode(dict(group, cases=cases)) == encode(target), 'Different example or control')
        if group['contract'] == behavior_agent.CONTRACT:
            ident, _, pos = project_answer._identity(p, group)
            if ident == a['id']:
                found.append((group, pos))
    require(len(found) == 1, 'Expected exactly one selected pair')
    group, pos = found[0]
    pair = group['cases'][pos:pos + 2]
    outcomes = {c['outcome'] for c in pair}
    status = 'error' if 'error' in outcomes else 'failed' if 'fail' in outcomes else 'supported'
    require(encode(a['cases']) == encode(pair) and a['status'] == status
            and a['function_outcomes'] == {c['id']: c['outcome'] for c in group['cases']},
            'Answer differs from recorded outcomes')
    packet, reply = behavior_agent.artifacts(p, group)
    require(a['request_sha256'] == sha(encode(packet)) and a['reply_sha256'] == sha(encode(reply))
            and a['source'] == dict(packet['target'], url=packet['source_url'])
            and any(f['path'] == group['path'] and f['blob'] == group['blob']
                    and f['sha256'] == group['sha256'] and not f['skip'] for f in report['release']['files']),
            'Source or supporting examples differ')
    source = dict(project=p, **a['source'])
    return {k + '.json': encode(v) for k, v in dict(docs, request=packet, reply=reply, source=source).items()}


def _hashes(files):
    return {name: sha(raw) for name, raw in files.items()}


def _make(docs, statement, stamp, previous, demo, *, target=None, reason=None):
    payload = _payload(docs)
    answer, p = docs['answer'], docs['answer']['project']
    require(type(demo) is bool and identity.timestamp(stamp) >= answer['observed_at'],
            'Publication precedes its test')
    require((target is None and reason is None) or
            (target is not None and re.fullmatch(DIGEST, target) and _text(reason)),
            'A correction needs an original and a reason')
    record = dict(schema=RECORD, previous=previous, corrects=target, demo=demo,
                  kind='correction' if target else 'release', reason=reason, statement=_text(statement),
                  question=answer['question'], project={k: p[k] for k in ('id', 'name', 'repo')},
                  tag=p['tag'], commit=p['commit'], status=answer['status'], published_at=stamp,
                  observed_at=answer['observed_at'], files=_hashes(payload))
    payload['record.json'] = encode(record)
    key = sha(payload['record.json'])
    row = dict(record, id=key)
    payload['index.html'] = release_page.detail(row, answer, demo=demo)
    # Preserve the original rendering. Any template drift must stop the build.
    bundle = dict(record=record, evidence=docs, page_sha256=sha(payload['index.html']))
    row['files'] = _hashes(payload)
    return key, bundle, row, payload


def _load(root):
    root = Path(root)
    folder = root / 'entries'
    require(not root.is_symlink() and not folder.is_symlink() and (not folder.exists() or folder.is_dir()),
            'Use an ordinary archive directory')
    children = {}
    for path in sorted(folder.iterdir()) if folder.exists() else ():
        require(path.is_file() and not path.is_symlink() and re.fullmatch(DIGEST + r'\.json', path.name),
                'Unexpected publication file')
        raw = path.read_bytes()
        pack = decode(raw)
        r = pack['record']
        parent = r['previous']
        require(parent not in children, 'Forked publication history')
        node = _make(pack['evidence'], r['statement'], r['published_at'], parent,
                     r['demo'], target=r['corrects'], reason=r['reason'])
        require(node[0] == path.stem and encode(node[1]) == raw, 'Changed publication or renderer')
        children[parent] = node
    chain, head = [], None
    while head in children:
        node = children.pop(head)
        _extend(chain, node)
        head = node[0]
    require(not children, 'Missing publication or cycle')
    return chain


def _extend(chain, node):
    key, pack, row, _ = node
    if chain:
        prior = chain[-1][2]
        require(row['published_at'] >= prior['published_at'], 'Backdated publication')
        require(all(row[k] == prior[k] for k in ('project', 'question', 'demo')),
                'Use a separate archive for another project or question')
    earlier = [e for e in chain if e[2]['tag'] == row['tag']]
    if row['corrects'] is None:
        require(not earlier, 'Tag already published. Correct the current wording instead.')
    else:
        require(earlier and row['corrects'] == earlier[-1][0]
                and row['statement'] != earlier[-1][2]['statement']
                and encode(pack['evidence']) == encode(earlier[-1][1]['evidence']),
                'A correction must change only the current wording for its release')
    chain.append(node)


def _save(root, chain, node):
    _extend(chain, node)
    folder = Path(root) / 'entries'
    folder.mkdir(parents=True, exist_ok=True)
    key, pack = node[:2]
    with (folder / (key + '.json')).open('xb') as f:
        f.write(encode(pack))
    return key


def append(root, docs, statement, published_at, *, demo=False):
    chain = _load(root)
    previous = chain[-1][0] if chain else None
    return _save(root, chain, _make(docs, statement, published_at, previous, demo))


def capture(root, site, plan, ident, statement, *, demo=False):
    """Only adopt a complete, verified standalone site from the current generator."""
    reports, results = project_site.read_site(site, with_tests=True)
    key = plan['project']['id']
    behavior.validate_plan(plan, reports[key]['project'])
    behavior.unpack(results[key], reports[key], plan)
    answer, = [r for r in project_answer.records(results[key]) if r['id'] == ident]
    docs = dict(answer=answer, plan=plan, result=results[key], report=reports[key])
    return append(root, docs, statement, identity.now(), demo=demo)


def correct(root, target, statement, reason, published_at):
    chain = _load(root)
    matches = [item for item in chain if item[0] == target]
    require(matches, 'Unknown publication')
    original = matches[0][1]
    return _save(root, chain, _make(original['evidence'], statement, published_at, chain[-1][0],
                                    original['record']['demo'], target=target, reason=reason))


def render(root):
    chain = _load(root)
    require(chain, 'No archived releases')
    expected = Path(root) / 'expected.json'
    require(not expected.is_symlink(), 'Invalid expected releases')
    tags = read(expected) if expected.exists() else []
    require(type(tags) is list and all(projects._tag(tag) for tag in tags)
            and len(set(tags)) == len(tags), 'Invalid expected releases')
    rows = [node[2] for node in chain]
    catalog = dict(schema=SCHEMA, entries=rows, project=rows[0]['project'], question=rows[0]['question'],
                   demo=rows[0]['demo'], missing=[tag for tag in tags if tag not in {r['tag'] for r in rows}])
    from . import release_changes
    files = {}
    release_changes.include(root, files, catalog)
    files.update({'index.html': release_page.index(catalog), 'catalog.json': encode(catalog)})
    for key, _, _, payload in chain:
        files.update({f'versions/{key}/{name}': raw for name, raw in payload.items()})
    files['SHA256SUMS'] = inventory(files)
    return files


def manifest(files):
    return dict(schema=MANIFEST, files=_hashes({k: v for k, v in files.items() if k.startswith('versions/')}))


def check(files, saved):
    require(set(saved) == {'schema', 'files'} and saved['schema'] == MANIFEST
            and type(saved['files']) is dict and saved['files'], 'Invalid retained release manifest')
    current = manifest(files)['files']
    prefix = {}
    for row in decode(files['catalog.json'])['entries']:
        root = 'versions/' + row['id'] + '/'
        group = {root + name: digest for name, digest in row['files'].items()}
        require(group and all(current.get(k) == v for k, v in group.items()),
                'An earlier publication is missing or changed')
        prefix.update(group)
        if len(prefix) >= len(saved['files']):
            break
    require(prefix == saved['files'], 'Incomplete or changed publication history')


def publish(files, root):
    payload = render(root)
    files.update({'releases/' + name: raw for name, raw in payload.items()})
    section = dict(path='releases/catalog.json', sha256=sha(payload['catalog.json']),
                   page='releases/index.html', page_sha256=sha(payload['index.html']))
    if 'compare.json' in payload:
        section['comparison'] = dict(path='releases/compare.json', sha256=sha(payload['compare.json']),
                                     page='releases/compare.html', page_sha256=sha(payload['compare.html']))
    return section


def parser(actions):
    commands = actions.add_parser('releases', help=__doc__).add_subparsers(dest='operation', required=True)
    from . import release_changes
    release_changes.parser(commands)
    add = commands.add_parser('capture', help='Preserve one verified question and its supporting files')
    add.add_argument('--site', type=Path, required=True)
    add.add_argument('--plan', type=Path, required=True)
    add.add_argument('--id', required=True)
    add.add_argument('--demo', action='store_true')
    edit = commands.add_parser('correct', help='Publish corrected wording with the original measurements')
    edit.add_argument('--target', required=True)
    edit.add_argument('--reason', required=True)
    build = commands.add_parser('build', help='Build a standalone history and check earlier manifests')
    build.add_argument('--out', type=Path, required=True)
    build.add_argument('--retain', type=Path, help='Save the immutable URL hashes outside the site')
    build.add_argument('--check', type=Path, action='append', default=[])
    for p in (add, edit, build):
        p.add_argument('--archive', type=Path, required=True)
    for p in (add, edit):
        p.add_argument('--statement', required=True)


def main(args):
    if args.operation in ('compare', 'trace', 'verify-trace'):
        from . import release_changes
        return release_changes.main(args)
    if args.operation == 'capture':
        print(capture(args.archive, args.site, read(args.plan), args.id, args.statement, demo=args.demo))
    elif args.operation == 'correct':
        print(correct(args.archive, args.target, args.statement, args.reason, identity.now()))
    else:
        files = render(args.archive)
        for pin in args.check:
            check(files, read(pin))
        if args.retain:
            require(not args.retain.resolve().is_relative_to(args.out.resolve()) and not args.retain.exists(),
                    'Retain a new manifest outside the site')
        write_tree(args.out, files, SCHEMA)
        if args.retain:
            with args.retain.open('xb') as f:
                f.write(encode(manifest(files)))
        print(len(manifest(files)['files']), 'immutable files')
    return 0
