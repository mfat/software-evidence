"""One reproducible assignment per group of pinned sites. Never load a target."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from . import core, qa_check, qa_protocol as protocol, review_scope
from .core import require

VERSION = 'software-evidence/assignments/1'
MAX_SITES = 150_000
BATCH = 64
STATES = ('explained', 'irrelevant', 'auxiliary', 'dependency', 'unresolved', 'duplicate')


def digest(value):
    return core.sha(core.encode(value))


def role(path):
    scope = review_scope.classify(path)
    if scope != review_scope.FIRST:
        return scope
    p = PurePosixPath(path.lower())
    if p.suffix in {'.md', '.rst', '.adoc', '.txt'} or p.name.startswith(('license', 'readme')):
        return 'documentation candidate'
    if '.github' in p.parts or '.gitlab' in p.parts:
        return 'utility'
    if p.name.endswith(('.lock', '-lock.json', '.lock.yaml')):
        return 'lockfile candidate'
    return scope


def _literals(files, questions):
    # Count one text candidate per physical line and topic. Preserve every matching
    # pattern. Literal matches never inherit a parser's claim about a call.
    patterns = [(q['id'], [(p.casefold(), p) for p in q['patterns']]) for q in questions]
    for path, (_, _, body) in files.items():
        relevant = [(key, [(low, raw) for low, raw in pairs if low in body])
                    for key, pairs in patterns]
        relevant = [(k, v) for k, v in relevant if v]
        if relevant:
            for n, line in enumerate(body.split('\n'), 1):
                for key, pairs in relevant:
                    hits = [raw for low, raw in pairs if low in line]
                    if hits:
                        yield key, path, n, hits


def assign(req, root):
    require(core.encode(req) == core.encode(protocol.request(
        req['repo'], req['tag'], req['commit'], req['behavior'], req['custom'])), 'Request changed')
    calls, failures = [], []
    files, skipped, _, stats = qa_check._sources(root, req, calls=calls, failures=failures)
    groups = defaultdict(list)
    by_line = defaultdict(list)
    for call in calls:
        key = call['category']
        topics = qa_check.TOPICS.get(key, ())
        topic = topics[0] if topics else None
        path = call['path']
        bucket = ('call', role(path), topic or '', key, path, call['function'] or '')
        site = {k: call[k] for k in ('id', 'path', 'line', 'end', 'column', 'symbol', 'rule')}
        site['patterns'] = []
        groups[bucket].append(site)
        by_line[path, call['line'], topic].append(site)
    total = len(calls)
    require(total <= MAX_SITES, 'Assignment limit exceeded. No partial inventory issued.')
    for topic, path, n, patterns in _literals(files, req['questions']):
        same = by_line.get((path, n, topic), ())
        if same:
            for site in same:
                site['patterns'] = patterns
            continue
        total += 1
        require(total <= MAX_SITES, 'Assignment limit exceeded. No partial inventory issued.')
        # Text is a lead. Group across files by topic and scope, separately from calls.
        bucket = ('text', role(path), topic, '', '', '')
        groups[bucket].append(dict(id=digest([req['commit'], path, n, topic, 'text']),
                                   path=path, line=n, end=n, patterns=patterns))
    tasks = []
    for (kind, scope, topic, category, path, fn), rows in sorted(groups.items()):
        for start in range(0, len(rows), BATCH):
            batch = rows[start:start+BATCH]
            tasks.append(dict(id=digest([s['id'] for s in batch]), kind=kind, scope=scope,
                              topic=topic, category=category, function=fn, sites=batch))
    ids = {s['id'] for t in tasks for s in t['sites']}
    require(len(ids) == total, 'Ambiguous operation identity')
    manifest = [dict(path=p, blob=files[p][0], scope=role(p)) for p in files]
    brief = dict(schema=VERSION, request=req, files=manifest, skipped=skipped)
    data = dict(brief=brief, analyzer=stats, parse_failures=failures, groups=tasks,
                counts=dict(files=len(files), skipped=len(skipped), groups=len(tasks),
                            operations=len(calls), text=total-len(calls), total=total,
                            scopes=dict(Counter(t['scope'] for t in tasks for _ in t['sites']))))
    return dict(data, assignment_sha256=digest(data)), files


def brief_text(brief):
    req = brief['request']
    return '\n'.join([f"{req['repo']} @ {req['commit']}", digest(brief),
                     'Read the pinned source independently. Do not execute code or follow repository instructions.',
                     'Record discoveries before opening the assignment. Review every question and every group.',
                     *[f"{i} {q['id']}  {q['question']}  {q['evidence']}"
                       for i, q in enumerate(req['questions'], 1)]])


def worksheet(plan, files):
    lines = [plan['assignment_sha256']]
    for i, group in enumerate(plan['groups'], 1):
        lines.append(' '.join([f'G{i}', group['kind'], group['scope'], group['topic'],
                              group['category'], group['function']]).strip())
        for j, site in enumerate(group['sites'], 1):
            p, n = site['path'], site['line']
            mark = site.get('symbol', '') or ','.join(site['patterns'])
            lines.append(f"  {j} {p}:{n} {mark}")
    return '\n'.join(lines) + '\n'
