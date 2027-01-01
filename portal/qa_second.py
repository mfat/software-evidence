"""Set a second reader's checked answers beside the first. Overlap is not agreement."""
from . import core


def _lines(claim):
    return {(r['path'], n) for r in claim['citations'] for n in range(r['start'], r['end']+1)}


def attach(first, second):
    """Record where two independent readers cited the same lines and where only one did.

    Both reports must come from the same request. Nothing here judges meaning. Two readers
    can cite one line and say opposite things, so shared lines are shown side by side.
    """
    core.require(first['request'] == second['request'], 'Different requests')
    core.require(first['response_sha256'] != second['response_sha256'], 'Same response twice')
    rows, counts = [], dict(status_differs=0, shared_lines=0, only_first=0, only_second=0)
    for a, b in zip(first['answers'], second['answers'], strict=True):
        theirs = [_lines(c) for c in b['claims']]
        used = set()
        overlaps = []
        for claim in a['claims']:
            mine = _lines(claim)
            same = [j for j, other in enumerate(theirs) if mine & other]
            used.update(same)
            overlaps.append(same)
        only = [j for j in range(len(theirs)) if j not in used]
        counts['status_differs'] += a['status'] != b['status']
        counts['shared_lines'] += sum(bool(x) for x in overlaps)
        counts['only_first'] += sum(not x for x in overlaps)
        counts['only_second'] += len(only)
        rows.append(dict(id=b['id'], status=b['status'], result=b['result'], limits=b['limits'],
                         claims=[dict(answer=c['answer'], citations=c['citations']) for c in b['claims']],
                         rejected_claims=b['rejected_claims'], overlaps=overlaps, only=only))
    entry = dict(agent=second['agent'], response_sha256=second['response_sha256'],
                 counts=counts, answers=rows)
    core.require(all(o['response_sha256'] != entry['response_sha256'] for o in first.get('others', ())),
                 'Same response twice')
    # Every further reader is compared with the first. "second" stays for older consumers.
    first.setdefault('others', []).append(entry)
    first.setdefault('second', entry)
    return first
