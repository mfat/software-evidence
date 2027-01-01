"""Check source identity, literal search results and independent static signals."""
from collections import Counter, defaultdict

from . import core, inventory_git, projects, project_scan, qa_protocol as protocol
from .language_adapters import adapter

# Candidate hints only. No effect, reachability or absence follows from a match.
TOPICS = {
    'network': ('network',),
    'process': ('processes',),
    'credentials': ('secrets-store',),
    'clipboard': ('personal-data',), 'file-write': ('files',),
    'plugin': ('dynamic-code',),
}
SAMPLE = 5


def _sources(root, req, *, calls=None, failures=None):
    commit = req['commit']
    if req['tag'] is not None:
        core.require(projects.local_tag(root, req['tag']) == commit, 'Release tag changed')
    files, skipped, signals = {}, [], defaultdict(list)
    stats = Counter()
    for name, oid, raw, reason in inventory_git.selected_files(root, commit, [], lambda p: True):
        if not reason:
            try:
                text = raw.decode('utf-8')
                protocol.path(name)
            except ValueError:
                reason = 'Unsupported path or non-UTF-8 content'
        if reason:
            skipped.append(dict(path=name, reason=reason))
            continue
        files[name] = (oid, text, text.casefold())
        if not adapter(name):
            stats['without_adapter'] += 1
            continue
        try:
            data = project_scan.scan('review', commit, [(name, oid, raw, '')])
        except (ValueError, AssertionError, RecursionError, OverflowError):
            stats['parse_failures'] += 1
            if failures is not None:
                failures.append(name)
            continue
        if data['counts']['skipped']:
            stats['parse_failures'] += 1
            if failures is not None:
                failures.append(name)
            continue
        stats['parsed'] += 1
        stats['sites'] += len(data['calls'])
        if calls is not None:
            calls.extend(data['calls'])
        for call in data['calls']:
            for topic in TOPICS.get(call['category'], ()):
                signals[topic].append(dict(path=name, line=call['line'], rule=call['rule']))
    return files, skipped, signals, dict(stats)


def _citation(ref, files):
    entry = files.get(ref['path'])
    if entry is None:
        return None
    oid, text, _ = entry
    # Split on LF only. Do not turn a terminal LF into a synthetic empty line.
    lines = text.removesuffix('\n').split('\n')
    if ref['end'] > len(lines) or '\n'.join(lines[ref['start']-1:ref['end']]) != ref['text']:
        return None
    return dict(ref, blob=oid)


def _claims(answer, files, digest):
    kept, rejected, dropped = [], 0, 0
    for claim in answer['claims']:
        refs = [match for ref in claim['citations'] if (match := _citation(ref, files))]
        dropped += len(claim['citations']) - len(refs)
        # Losing even one citation can change the scope of a compound argument.
        if not refs or len(refs) != len(claim['citations']):
            rejected += 1
            continue
        identity = core.sha(core.encode([digest, answer['id'], claim]))
        kept.append(dict(id=identity, answer=claim['answer'], citations=refs,
                         meaning='unreviewed'))
    return kept, rejected, dropped


def _search(files, search, origin, cited):
    needle = search['pattern'].casefold()
    count = hits = 0
    examples = []
    outside = False
    for name, (_, _, body) in files.items():
        if not any(p == '.' or name == p or name.startswith(p + '/') for p in search['paths']):
            continue
        count += 1
        if needle not in body:
            continue
        hits += 1
        # One example per matching file, prefer a line outside the submitted ranges.
        offset, line, first = 0, 1, None
        while (pos := body.find(needle, offset)) >= 0:
            line += body.count('\n', offset, pos)
            first = first or line
            if (name, line) not in cited:
                outside = True
                break
            offset = body.find('\n', pos)
            if offset < 0:
                break
            offset += 1
            line += 1
        else:
            line = first
        if len(examples) < SAMPLE:
            examples.append(dict(path=name, line=line))
    return dict(search, origin=origin, files=count, matching_files=hits,
                outside_citations=outside, examples=examples)


def check(req, reply, root, *, page_context=None, sources=None):
    protocol.validate(req, reply)
    files, skipped, signals, stats = _sources(root, req)
    if sources is not None:
        sources.update(files)
    answers = []
    for q, a in zip(req['questions'], reply['answers'], strict=True):
        claims, rejected, dropped = _claims(a, files, req['request_sha256'])
        cited = {(r['path'], i) for c in claims for r in c['citations']
                 for i in range(r['start'], r['end']+1)}
        searches = [_search(files, dict(pattern=p, paths=['.']), 'standard', cited)
                    for p in q['patterns']]
        searches.extend(_search(files, s, 'agent', cited) for s in a['searches'])
        sites = signals[q['id']] if q['group'] == 'trust' else []
        uncovered = [s for s in sites if (s['path'], s['line']) not in cited]
        flags = []
        if a['status'] == 'unsure':
            flags.append('Reader unsure')
        if not files or any(not s['files'] for s in searches):
            flags.append('Empty search scope')
        if any(s['outside_citations'] for s in searches) or uncovered:
            flags.append('Additional candidates outside cited lines')
        if a['status'] == 'not_found' and skipped:
            flags.append('Files skipped')
        if rejected or (a['status'] == 'found' and not claims):
            flags.append('Missing or invalid support')
            result = 'rejected'
        elif a['status'] == 'unsure':
            result = 'coverage_gap'
        elif claims:
            result = 'citations_matched'
        elif flags:
            result = 'needs_review'
        else:
            result = 'no_search_hits'
        answers.append(dict(id=q['id'], status=a['status'], limits=a['limits'], claims=claims,
                            rejected_claims=rejected, dropped_citations=dropped, searches=searches,
                            static_sites=len(sites), outside_sites=len(uncovered),
                            examples=(uncovered or sites)[:SAMPLE], flags=flags, result=result))
    counts = {key: sum(a['result'] == key for a in answers)
              for key in ('citations_matched', 'no_search_hits', 'needs_review', 'rejected', 'coverage_gap')}
    counts.update(claims=sum(len(a['claims']) for a in answers),
                  rejected_claims=sum(a['rejected_claims'] for a in answers),
                  dropped_citations=sum(a['dropped_citations'] for a in answers))
    if page_context is not None:
        from .qa_context import landmarks
        page_context.update(landmarks(files, answers))
    return dict(schema='software-evidence/qa-report/1', request=req, agent=reply['agent'],
                response_sha256=core.sha(core.encode(reply)), counts=counts, answers=answers,
                files=len(files), skipped=skipped, analyzer=stats)


SEVERITY = ('unreviewed', 'supported', 'inconclusive', 'incorrect')


def adjudicate(report, review):
    """Apply a separate operator-supplied assessment only to the exact replay.

    The first assessment keeps the original fields. Later ones are listed beside it and
    never replace it. The claim's meaning is the most severe verdict any reviewer gave.
    """
    names = 'request_sha256 response_sha256 reviewer decisions'
    protocol.fields(review, names + (' kind' if type(review) is dict and 'kind' in review else ''))
    core.require(review['request_sha256'] == report['request']['request_sha256']
                 and review['response_sha256'] == report['response_sha256'], 'Wrong review digest')
    reviewer = protocol.string(review['reviewer'], 100)
    kind = review.get('kind')
    core.require(kind in (None, 'human', 'model'), 'Reviewer kind is human or model')
    every = [c for a in report['answers'] for c in a['claims']]
    seen = report.get('reviewers')
    if seen is None:
        # A single unlabelled review is recorded on its claims only.
        first = next((c['reviewer'] for c in every if 'reviewer' in c), None)
        seen = [dict(reviewer=first)] if first is not None else []
    core.require(reviewer not in [r['reviewer'] for r in seen], 'Repeated reviewer')
    claims = {c['id']: c for a in report['answers'] for c in a['claims']}
    total = len(claims)
    for decision in protocol.array(review['decisions'], 1, total):
        protocol.fields(decision, 'id verdict reason')
        claim = claims.pop(protocol.string(decision['id'], 64), None)
        verdict = decision['verdict']
        core.require(claim is not None and verdict in ('supported', 'incorrect', 'inconclusive'),
                     'Unknown or repeated claim or verdict')
        row = dict(reviewer=reviewer, reason=protocol.string(decision['reason'], 600))
        if kind:
            row['reviewer_kind'] = kind
        if 'reviewer' not in claim:
            claim.update(row, meaning=verdict)
        else:
            claim.setdefault('more_reviews', []).append(dict(row, verdict=verdict))
            claim.setdefault('first_verdict', claim['meaning'])
            if SEVERITY.index(verdict) > SEVERITY.index(claim['meaning']):
                claim['meaning'] = verdict
    seen.append(dict(reviewer=reviewer, kind=kind) if kind else dict(reviewer=reviewer))
    if len(seen) > 1 or kind:
        report['reviewers'] = seen
    report['judgments'] = dict(Counter(c['meaning'] for a in report['answers'] for c in a['claims']))
    return report


def template(report, reviewer, kind):
    """A review to fill in. Every verdict starts invalid, so an untouched file is refused."""
    rows = [dict(id=c['id'], verdict='TODO', reason=f'TODO · {i}.{j} · {c["answer"]}'[:600])
            for i, a in enumerate(report['answers'], 1) for j, c in enumerate(a['claims'], 1)]
    return dict(request_sha256=report['request']['request_sha256'],
                response_sha256=report['response_sha256'], reviewer=reviewer, kind=kind, decisions=rows)
