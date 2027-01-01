"""Check someone else's published review against your own run.

The publisher chose the scanners, the statements to show and the moment of publication. A
reviewer repeats the check from a trusted copy of this tool and a clone they fetched
themselves, with every built-in static scanner on, and lists each difference. The published
report is untrusted input. Nothing from the target or the publisher configures this run.
"""
from . import core, inventory_git, qa_check, qa_protocol as protocol, qa_reported, scanners, tool
from .core import require

SCHEMA = 'software-evidence/qa-audit/1'
LIMIT = ('This check cannot tell whether other AI scans were run and left unpublished, and it does not judge '
         'whether the statements are right. Run your own AI scanner for that.')


def rebuild(report):
    """Turn the published report back into the reply it claims to show."""
    try:
        answers = [dict(id=a['id'], status=a['status'], limits=a['limits'],
                        claims=[dict(answer=c['answer'],
                                     citations=[{k: r[k] for k in ('path', 'start', 'end', 'text')} for r in c['citations']])
                                for c in a['claims']],
                        searches=[dict(pattern=s['pattern'], paths=s['paths']) for s in a['searches']
                                  if s['origin'] == 'agent'])
                   for a in report['answers']]
        return dict(request_sha256=report['request']['request_sha256'], agent=report['agent'], answers=answers)
    except (KeyError, TypeError, AttributeError):
        raise ValueError('The published report is not a review report') from None


def _newer(root, commit, tag):
    """Release tags in the reviewer's clone that contain the reviewed commit and are not it."""
    try:
        raw = inventory_git._git(root, 'tag', '--contains', commit).decode('utf-8', 'replace')
    except ValueError:
        return None
    return sorted(name for name in raw.split('\n') if name and name != tag)[:20]


def _statements(report):
    return {(a['id'], c['answer']) for a in report['answers'] for c in a['claims']}


def audit(published, root, reply=None, chosen=None):
    """Return every difference between the published report and the reviewer's own run."""
    require(type(published) is dict and published.get('schema') == 'software-evidence/qa-report/1',
            'The published report is not a review report')
    req = published.get('request')
    require(type(req) is dict, 'The published report is not a review report')
    rows = []

    def add(level, what, detail):
        rows.append(dict(level=level, what=what, detail=detail))
    shown = rebuild(published)
    chosen = chosen or scanners.ALL
    try:
        reported = qa_reported.rebuild(published['reported'], req) if 'reported' in published else None
        mine = qa_check.check(req, shown, root, chosen=chosen, reported=reported)
    except (ValueError, KeyError, TypeError) as error:
        # A changed question list, a moved tag or malformed statements end the comparison here.
        add('difference', 'The published review could not be repeated', str(error)[:300])
        return dict(schema=SCHEMA, repo=req.get('repo'), tag=req.get('tag'), commit=req.get('commit'),
                    differences=1, findings=rows, limit=LIMIT)
    # 1. Which static scanners ran.
    theirs = published.get('scanners')
    if theirs is None:
        add('difference', 'The published report does not say which static scanners ran',
            'It was made before that was recorded, or the list was removed.')
    else:
        try:
            state = {r['name']: bool(r['enabled']) for r in theirs}
        except (KeyError, TypeError):
            state = {}
            add('difference', 'The published list of static scanners is malformed', '')
        for name in sorted(chosen.enabled):
            if state.get(name) is False:
                add('difference', f'Static scanner "{name}" was switched off by the publisher',
                    'This run had it on. Call sites it finds are missing from the published review.')
            elif name not in state:
                add('difference', f'Static scanner "{name}" is not in the published list', '')
        for name in sorted(set(state) - set(chosen.available)):
            add('cannot_check', f'The publisher used a static scanner this installation does not have: "{name}"',
                'Its call sites cannot be reproduced here.')
    # 1b. Which copy of the tool made the report. The statement is the publisher's own.
    add(*tool.judge(published.get('tool')))
    if published.get('runtime') is not None:
        add('cannot_check', 'The published review shows what the program did when it was run',
            'This check does not run the program. Repeat it with: python3 -m portal qa runtime --git CLONE, '
            'then compare. Runs can differ, so compare the kinds of behaviour.')
    # 2. Quotes.
    if mine['counts']['rejected_claims'] or mine['counts']['dropped_citations']:
        add('difference', f'{mine["counts"]["rejected_claims"]} published statements quote lines that are not in this version',
            f'{mine["counts"]["dropped_citations"]} single quotes failed. The published page shows them as confirmed.')
    # 3. Coverage numbers, overall and per question.
    for key, label in (('files', 'files read'),):
        if published.get(key) != mine[key]:
            add('difference', f'Different number of {label}', f'published {published.get(key)}, this run {mine[key]}')
    if len(published.get('skipped', ())) != len(mine['skipped']):
        add('difference', 'Different number of files that could not be read',
            f'published {len(published.get("skipped", ()))}, this run {len(mine["skipped"])}')
    for theirs_a, mine_a in zip(published['answers'], mine['answers'], strict=True):
        for key, label in (('static_sites', 'call sites found by static scanners'),
                           ('outside_sites', 'call sites not quoted'),
                           ('outside_own_sites', 'call sites in the project’s own code not quoted')):
            a, b = theirs_a.get(key), mine_a[key]
            if a != b:
                add('difference', f'{mine_a["id"]}: different number of {label}', f'published {a}, this run {b}')
        if theirs_a.get('result') != mine_a['result'] or theirs_a.get('flags') != mine_a['flags']:
            add('difference', f'{mine_a["id"]}: the published result or warnings differ',
                f'published {theirs_a.get("result")} {theirs_a.get("flags")}, this run {mine_a["result"]} {mine_a["flags"]}')
    # 3b. Call sites reported by an AI scanner or a person.
    if 'reported' in published:
        theirs_r = {r.get('name'): r for r in published['reported']}
        shown_n, _, left_n = qa_reported.totals(published['reported'])
        for r in mine.get('reported', ()):
            if r['left_out']:
                add('difference', f'{qa_reported.count(len(r["left_out"]))} reported by "{r["name"]}": the quoted line is not in this version',
                    '; '.join(f'{s["path"]}:{s["line"]} {s["reason"]}' for s in r['left_out'][:5]))
            before = {(s['path'], s['line'], s['category']): s for s in theirs_r[r['name']]['call_sites']}
            for s in r['call_sites']:
                old = before[s['path'], s['line'], s['category']]
                if bool(old.get('static_rules_total')) != bool(s['static_rules_total']):
                    add('difference', f'{s["path"]}:{s["line"]}: the published review and this run disagree on whether a static scanner found this line',
                        f'published {old.get("static_rules")}, this run {s["static_rules"]}')
                if old.get('quoted') != s['quoted'] or old.get('question') != s['question']:
                    add('difference', f'{s["path"]}:{s["line"]}: the published details of this reported call site differ', '')
        add('cannot_check', f'{qa_reported.count(shown_n)} reported by an AI scanner or a person, not by a static scanner',
            qa_reported.CHECKED + ' Reporter names are self-reported. The published report says '
            f'{left_n} reported call sites were left out, which cannot be checked without the original files.')
    # 4. The original reply, when the reviewer has it.
    if reply is None:
        left = published.get('counts', {}).get('rejected_claims')
        add('cannot_check', 'Statements the publisher left out',
            f'Without the original reply this cannot be checked. The published report says {left} were left out.')
    else:
        digest = core.sha(core.encode(reply))
        if digest != published.get('response_sha256'):
            add('difference', 'The reply you supplied is not the one the published report names',
                f'published {published.get("response_sha256")}, supplied {digest}')
        try:
            full = qa_check.check(req, reply, root, chosen=chosen)
        except (ValueError, KeyError, TypeError) as error:
            add('difference', 'The supplied reply could not be checked', str(error)[:300])
        else:
            hidden = sorted(_statements(full) - _statements(published))
            extra = sorted(_statements(published) - _statements(full))
            if hidden:
                add('difference', f'{len(hidden)} statements with confirmed quotes are in the reply and not in the published review',
                    '; '.join(f'{q}: {text[:120]}' for q, text in hidden[:5]))
            if extra:
                add('difference', f'{len(extra)} published statements are not in the reply',
                    '; '.join(f'{q}: {text[:120]}' for q, text in extra[:5]))
    # 5. Newer versions and things only a person can judge.
    newer = _newer(root, req['commit'], req['tag'])
    if newer:
        add('note', f'Your clone has {len(newer)} later release tags that contain this version',
            'The review describes an older version: ' + ', '.join(newer[:8]))
    reviewed = sum('reviewer' in c for a in published['answers'] for c in a['claims'])
    if reviewed:
        add('cannot_check', f'{reviewed} statements carry a reviewer verdict',
            'Reviewer names are self-reported and are not verified by this check.')
    return dict(schema=SCHEMA, repo=req['repo'], tag=req['tag'], commit=req['commit'], tool_here=dict(tool.current()),
                scanners_here=[dict(name=r['name'], enabled=r['enabled'], files=r['files'], call_sites=r['call_sites'])
                               for r in mine['scanners']],
                differences=sum(r['level'] == 'difference' for r in rows), findings=rows, limit=LIMIT)


def summary(result):
    lines = [f'{result["repo"]} {result["tag"] or ""} {result["commit"]}',
             f'{result["differences"]} differences from the published review']
    if 'tool_here' in result:
        lines.append('Your copy of the tool: ' + tool.describe(result['tool_here']))
    for level, title in (('difference', 'DIFFERENT'), ('cannot_check', 'CANNOT CHECK'), ('note', 'NOTE')):
        for row in result['findings']:
            if row['level'] == level:
                lines.append(f'  {title}: {row["what"]}' + (f' · {row["detail"]}' if row['detail'] else ''))
    lines.append(result['limit'])
    return '\n'.join(lines)
