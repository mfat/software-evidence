"""Score pinned assignment replays against source-reviewed, coordinate-bound labels."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from portal import core, review_scope
from portal.core import require
from tools.assignment_trial import ROOT, identity
from tools.benchmark import rank


def records(path):
    return [s.split('\t') for s in path.read_text(encoding='utf-8').splitlines()]


def points(report, reader):
    """IDs in the label files are scoped to this assignment and reader."""
    for i, d in enumerate(reader['discovery']['findings'], 1):
        ref = d['citation']
        yield f'D{i}', ('discovery',ref['path'],ref['start'],ref['end'],d['topic'],
                       d['statement'],review_scope.classify(ref['path']))
    for i, group in enumerate(report['assignment']['groups'], 1):
        decision = reader['groups'][f'G{i}']
        for j, site in enumerate(group['sites'], 1):
            if reader['sites'][site['id']] != 'explained':
                continue
            key = f'G{i}.{j}'
            note = decision.get('overrides', {}).get(key, decision)['reason']
            yield key, (group['kind'],site['path'],site['line'],site['end'],
                        group['category'] or group['topic'],note,group['scope'])


def sample(candidates):
    pools = defaultdict(list)
    for k, (kind, path, lo, hi, topic, note, scope) in candidates.items():
        ordinal = int(k[1:]) if kind == 'discovery' else k
        pools[kind].append((rank([path,lo,topic,ordinal]),k))
    for pool in (pools['discovery'], pools['call'] or pools['text']):
        for _, k in sorted(pool)[:2]:
            yield k


def check_recall(candidates, facts, reader_no):
    seen = set()
    for i, (span, _, a, b) in enumerate(facts):
        path, rg = span.rsplit(':', 1)
        lo, hi = map(int, rg.split('-'))
        key = (a,b)[reader_no]
        if key == '-':
            continue
        _, p, start, end, _, _, _ = candidates[key]
        require(p == path and start <= hi and end >= lo, 'Recall label outside reference range')
        seen.add(i)
    return seen


def legacy_proxy(report, reader):
    """Counterfactual only. Use cited sites as ranges, and preserve the original broad fanout."""
    old = dict(network=['network','telemetry','updates'],process=['processes','shell','secrets-flow'],
               credentials=['secrets-store'],logging=['secrets-flow'],clipboard=['personal-data'],
               **{'file-write':['files'],'plugin':['dynamic-code'],'file-open':['files']})
    hits, anchors = defaultdict(set), defaultdict(set)
    plan = report['assignment']
    for i, g in enumerate(plan['groups'],1):
        for s in g['sites']:
            loc = (s['path'], s['line'])
            anchors[f'G{i}'].add(loc)
            for topic in old.get(g['category'],[]):
                hits[topic].add(loc)
            if s['patterns']:
                hits[g['topic']].add(loc)
    for i, d in enumerate(reader['discovery']['findings'],1):
        ref = d['citation']
        anchors[f'D{i}'].update((ref['path'],n) for n in range(ref['start'],ref['end']+1))
    flags = 0
    for topic, question in reader['questions'].items():
        covered = set().union(*(anchors[k] for k in question.get('refs',[])))
        flags += int(bool(question['action']=='open' or hits[topic]-covered
                          or (question['action']=='search' and
                              (plan['brief']['skipped'] or question['search']['matching_files']))))
    return flags


def score_one(report, facts, judgments):
    plan = report['assignment']
    counts = plan['counts']
    c = Counter({k:v for k,v in counts.items() if isinstance(v,int)})
    for key, value in report['comparison'].items():
        if key in c:
            require(c[key] == value, 'Inconsistent comparison denominator')
        c[key] = value
    c.update(facts=len(facts), disputed_groups=len(report['queue']), gaps=len(report['gaps']),
             leads=len(report['leads']), parse_failures=len(plan['parse_failures']),
             unsupported=plan['analyzer'].get('without_adapter',0),
             overlapping_pairs=len(report['shared_ranges']))
    for row in report['queue']:
        c['disputed_sites'] += len(row['members'])
    c['open_questions'] = sum('reader' in row for row in report['gaps'])
    c['unresolved_sites'] = sum(len(row.get('members', [])) for row in report['gaps'])
    c['parsed'] = plan['analyzer'].get('parsed', 0)
    calls = {s['id'] for g in plan['groups'] if g['kind']=='call' for s in g['sites']}
    require(len(calls)==counts['operations']==plan['analyzer'].get('sites',0),'Lost or duplicated calls')
    require(counts['total'] == counts['text'] + len(calls), 'Incorrect site total')
    require(c['files'] == c['parsed'] + c['unsupported'] + c['parse_failures'], 'Incomplete file count')
    tracked = set()
    for i, (span, *_) in enumerate(facts):
        path, rg = span.rsplit(':', 1)
        lo, hi = map(int, rg.split('-'))
        if any(s['path'] == path and s['line'] <= hi and s['end'] >= lo
               for g in plan['groups'] for s in g['sites']):
            tracked.add(i)
    c['anchors_in_inventory'] = len(tracked)
    for g in plan['groups']:
        role = ('first' if g['scope']==review_scope.FIRST else
                'vendor' if g['scope']=='dependency candidate' else 'auxiliary')
        c[g['kind']+'_'+role] += len(g['sites'])
    require(len(report['readers']) == 2, 'Requires both readers')
    recovered, blind = [], []
    for i, reader in enumerate(report['readers']):
        label = 'AB'[i]
        require(reader['reader']==label and len(reader['questions'])==21, 'Incomplete questions')
        require(len(reader['sites'])==counts['total'] and len(reader['groups'])==counts['groups'],
                'Incomplete assignments')
        sub = Counter(reader['question_counts'])
        sub.update({'sites_'+k:v for k,v in reader['disposition_counts'].items()})
        sub.update(questions=len(reader['questions']),assigned=len(reader['groups']),
                   classified=len(reader['sites']), prior_proxy=legacy_proxy(report,reader),
                   unresolved_calls=sum(reader['sites'][x]=='unresolved' for x in calls),
                   discoveries=len(reader['discovery']['findings']),
                   outside=sum(d['overlap']=='outside inventory' for d in reader['discovery']['findings']),
                   overlap_claims=len({pair[i] for pair in report['shared_ranges']}))
        candidates = dict(points(report, reader))
        recovered.append(check_recall(candidates,facts,i))
        sub['recovered'] = len(recovered[-1])
        blind.append({n for n in recovered[-1] if facts[n][2+i].startswith('D')})
        sub['blind_recovered'] = len(blind[-1])
        sub['overrides'] = sum(len(g.get('overrides', {})) for g in reader['groups'].values())
        for item in sample(candidates):
            kind, _, _, _, _, _, scope = candidates[item]
            verdict, note = judgments.pop(label+item)
            require(verdict in ('supported','incorrect','inconclusive') and note,'Invalid judgment')
            sub[kind+'_'+verdict] += 1
            if scope == review_scope.FIRST:
                sub[kind+'_first_'+verdict] += 1
        c.update({label+'_'+k:v for k,v in sub.items()})
    c.update(union=len(set.union(*recovered)),both=len(set.intersection(*recovered)))
    c['uncovered_misses'] = len(set(range(len(facts))) - tracked - set.union(*recovered))
    for qa, qb in zip(*(r['questions'].values() for r in report['readers']), strict=True):
        c['both_cite'] += int(qa['action'] == qb['action'] == 'cite')
        c['either_cite'] += int('cite' in (qa['action'], qb['action']))
    c.update(blind_union=len(set.union(*blind)), blind_both=len(set.intersection(*blind)))
    require(not judgments, 'Unmatched labels')
    return dict(c)


def score(directory, labels=ROOT):
    require(identity()==core.read(ROOT/'freeze.json'),'Wrong trial revision')
    facts, judgments = defaultdict(list), defaultdict(dict)
    references = records(ROOT/'reference.tsv')
    decisions = records(labels/'recall.tsv')
    for (key,span,statement),(ref,place,a,b) in zip(references,decisions,strict=True):
        require((ref,place)==(key,span),'Reference mismatch')
        facts[key].append((span,statement,a,b))
    for key, sample_id, verdict, note in records(labels/'audit.tsv'):
        require(sample_id not in judgments[key], 'Duplicate label')
        judgments[key][sample_id]=(verdict,note)
    results, pooled = [], Counter()
    for pin in core.read(ROOT/'pins.json'):
        key = pin['repo'].split('/')[1]
        report = core.read(directory/key/'site/report.json')
        req = report['assignment']['brief']['request']
        require((req['repo'],req['commit'])==(pin['repo'],pin['commit']), 'Pin mismatch')
        for label, reader in zip('AB', report['readers'], strict=True):
            for suffix in ('work', 'blind'):
                path = ROOT/'readings'/label/(key+'.'+suffix)
                require(core.sha(path.read_bytes()) == reader[suffix+'_sha256'], 'Reader digest changed')
        row = score_one(report,facts.pop(key),judgments.pop(key))
        pooled.update(row)
        results.append(dict(repo=pin['repo'],counts=row,report_sha256=core.sha(core.encode(report))))
    require(not judgments and not facts,'Unmatched project')
    return dict(projects=results,pooled=dict(pooled))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    args = parser.parse_args()
    print(core.encode(score(args.directory)).decode(),end='')
