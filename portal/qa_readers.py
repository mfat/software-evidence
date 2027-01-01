"""Reconcile complete assignments against replayed sites, never against another reader's prose."""
from collections import Counter, defaultdict
from pathlib import Path
import re

from . import core, qa_inventory as inv, qa_protocol as protocol, qa_check
from .core import require


def _lines(path):
    path = Path(path)
    require(path.is_file() and path.stat().st_size <= 16*1024*1024, 'Expected a bounded reader file')
    lines = path.read_text(encoding='utf-8').splitlines()
    require(bool(lines), 'Empty submission')
    return lines[0], [protocol.string(s, 1500) for s in lines[1:] if s.strip()]


def discoveries(plan, files, path):
    key, lines = _lines(path)
    require(key == inv.digest(plan['brief']), 'Wrong discovery brief')
    require(1 <= len(lines) <= 500, 'Supply a discovery pass or an explicit limit')
    qs = {q['id'] for q in plan['brief']['request']['questions']}
    points = defaultdict(set)
    for group in plan['groups']:
        for site in group['sites']:
            points[site['path'], site['line']].add(group['topic'])
    result = []
    for line in lines:
        if line.startswith('none '):
            require(len(lines) == 1, 'Unexpected discovery limit')
            return dict(limit=protocol.string(line[5:], 600), findings=[])
        topic, span, text = line.split(' ', 2)
        require(topic in qs, 'Unknown discovery topic')
        name, bounds = span.rsplit(':', 1)
        protocol.path(name)
        require(name in files and re.fullmatch(r'[1-9]\d{0,7}-[1-9]\d{0,7}', bounds),
                'Unknown discovery source or invalid range')
        lo, hi = map(int, bounds.split('-'))
        require(lo <= hi < lo + 60, 'Expected at most 60 lines')
        raw = files[name][1].removesuffix('\n').split('\n')
        quote = protocol.string('\n'.join(raw[lo-1:hi]), 8192, multiline=True)
        ref = qa_check._citation(dict(path=name, start=lo, end=hi, text=quote), files)
        require(ref is not None, 'Discovery outside source')
        matched = set().union(*(points.get((name, i), set()) for i in range(lo, hi+1)))
        result.append(dict(id=inv.digest([key, topic, name, lo, hi]), topic=topic,
                           citation=ref, statement=protocol.string(text, 600),
                           overlap='same topic' if topic in matched else
                           'other topic' if matched else 'outside inventory'))
    require(len({x['id'] for x in result}) == len(result), 'Repeated discovery')
    return dict(limit=None, findings=result)


def _classify(row, index, groups):
    status, note = row.split(' ', 1)
    require(status in inv.STATES, 'Unknown disposition')
    protocol.string(note, 600)
    item = dict(status=status, reason=note)
    if status == 'duplicate':
        target, reason = note.split(' ', 1)
        require(target in groups and target != index and groups[target]['status'] == 'explained',
                'A duplicate must point to an earlier explained group')
        item.update(target=target, reason=protocol.string(reason, 600))
    return item


def _read_groups(rows, plan):
    decisions, sites = {}, {}
    for i, task in enumerate(plan['groups'], 1):
        key = f'G{i}'
        require(key in rows, f'Missing group {key}')
        group = _classify(rows.pop(key), key, decisions)
        decisions[key] = group
        for j, site in enumerate(task['sites'], 1):
            sub = f'{key}.{j}'
            if sub in rows:
                choice = _classify(rows.pop(sub), key, decisions)
                group.setdefault('overrides', {})[sub] = choice
            else:
                choice = group
            sites[site['id']] = choice['status']
    require(len(sites) == plan['counts']['total'], 'Incomplete site accounting')
    return decisions, sites


def read(plan, files, reader, blind, work):
    protocol.string(reader, 80)
    discovery = discoveries(plan, files, blind)
    header, lines = _lines(work)
    require(header == plan['assignment_sha256'] + ' ' + core.sha(Path(blind).read_bytes()),
            'Wrong assignment or changed discovery pass')
    rows = {}
    for line in lines:
        label, value = line.split(' ', 1)
        require(label not in rows, 'Duplicate task')
        rows[label] = value
    groups, sites = _read_groups(rows, plan)
    findings = {f'D{i}': d for i, d in enumerate(discovery['findings'], 1)}
    questions = {}
    for i, q in enumerate(plan['brief']['request']['questions'], 1):
        key = f'Q{i}'
        require(key in rows, f'Missing question {key}')
        action, detail = rows.pop(key).split(' ', 1)
        protocol.string(detail, 600)
        answer = dict(action=action)
        if action == 'cite':
            refs = detail.split(',')
            require(len(set(refs)) == len(refs) and all(
                r in findings or (r in groups and groups[r]['status'] in
                                  ('explained', 'auxiliary', 'dependency', 'duplicate')) for r in refs),
                    'Cite a discovery or a substantive group')
            answer['refs'] = refs
        elif action == 'search':
            search = dict(pattern=protocol.string(detail, 100), paths=['.'])
            answer['search'] = qa_check._search(files, search, 'agent', set())
        else:
            require(action == 'open', 'Unknown question action')
            answer['limit'] = detail
        questions[q['id']] = answer
    require(not rows, 'Unknown group, override or question')
    return dict(reader=reader, groups=groups, sites=sites, discovery=discovery, questions=questions,
                work_sha256=core.sha(Path(work).read_bytes()), blind_sha256=core.sha(Path(blind).read_bytes()),
                disposition_counts=dict(Counter(sites.values())),
                question_counts=dict(Counter(a['action'] for a in questions.values())))


def _discovery_pairs(a, b):
    # A range overlap is evidence of a shared location, never semantic agreement.
    index = defaultdict(set)
    for j, other in enumerate(b):
        ref = other['citation']
        for n in range(ref['start'], ref['end']+1):
            index[other['topic'], ref['path'], n].add(j)
    pairs = []
    for i, first in enumerate(a):
        ref = first['citation']
        hits = set().union(*(index.get((first['topic'], ref['path'], n), set())
                             for n in range(ref['start'], ref['end']+1)))
        pairs.extend([i+1, j+1] for j in sorted(hits))
    return pairs


def reconcile(plan, readers):
    require(1 <= len(readers) <= 2 and len({r['reader'] for r in readers}) == len(readers),
            'Supply one or two distinct readers')
    queue, gaps, leads = [], [], []
    counts = Counter()
    for i, task in enumerate(plan['groups'], 1):
        disputed, unresolved, different = [], [], []
        for j, site in enumerate(task['sites'], 1):
            values = [r['sites'][site['id']] for r in readers]
            if 'unresolved' in values:
                unresolved.append(j)
            if len(values) == 2:
                stats = task['kind']
                counts[stats] += 1
                counts[stats+'_same'] += int(values[0] == values[1])
                counts[stats+'_both_unresolved'] += int(values == ['unresolved']*2)
                if values[0] != values[1]:
                    if 'irrelevant' in values and set(values) & {'explained', 'duplicate'}:
                        disputed.append(j)
                    elif 'unresolved' not in values:
                        different.append(j)
        for collection, items, reason in [(queue, disputed, 'Relevance disputed'),
                                          (gaps, unresolved, 'Unresolved sites'),
                                          (leads, different, 'Classification differs')]:
            if items:
                collection.append(dict(group=f'G{i}', members=items, reason=reason))
    for reader in readers:
        for topic, response in reader['questions'].items():
            if response['action'] == 'open':
                gaps.append(dict(reader=reader['reader'], topic=topic, reason=response['limit']))
            elif response['action'] == 'search':
                search = response['search']
                if not search['files']:
                    gaps.append(dict(reader=reader['reader'], topic=topic, reason='Empty search scope'))
                elif search['matching_files']:
                    leads.append(dict(reader=reader['reader'], topic=topic, reason='Search has hits'))
        for i, d in enumerate(reader['discovery']['findings'], 1):
            if d['overlap'] != 'same topic':
                leads.append(dict(reader=reader['reader'], topic=d['topic'], discovery=f'D{i}',
                                  reason=d['overlap']))
    for kind in ('skipped', 'parse_failures'):
        n = len(plan['brief']['skipped'] if kind == 'skipped' else plan[kind])
        if n:
            gaps.append(dict(reason=kind, count=n))
    pairs = _discovery_pairs(*(r['discovery']['findings'] for r in readers)) if len(readers)==2 else []
    return dict(schema='software-evidence/reconciliation/1', assignment=plan, readers=readers,
                queue=queue, gaps=gaps, leads=leads, comparison=dict(counts), shared_ranges=pairs)
