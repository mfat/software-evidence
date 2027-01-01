"""Compare two checked reviews of one repository at different commits.

An AI scanner cites different lines on different days. So every difference is first tested
against the source itself: was the quoted text present at the other commit or not?
"""
from collections import Counter

from . import core, shell
from .qa_check import _own
from .render import e
from .qa_page import STYLE, REVIEW_STYLE, SCANNER, _source, _count, source


LINES = 12


def _norm(text):
    # Indentation and line numbers move between releases. Compare the words on each line.
    return '\n'.join(line.strip() for line in text.split('\n')).strip()


def _tree(files):
    """The stripped, non-empty lines of every readable file."""
    return {path: {line.strip() for line in text.split('\n')} - {''} for path, (_, text, _) in files.items()}


def _claims(answer, cited_other, tree_other, side):
    rows = []
    for claim in answer['claims']:
        refs = []
        for ref in claim['citations']:
            # Only the same path is searched. A renamed file reads as entirely new.
            known = tree_other.get(ref['path'], set())
            changed = [line for line in ref['text'].split('\n') if line.strip() and line.strip() not in known]
            state = 'same' if _norm(ref['text']) in cited_other else 'absent' if changed else 'present'
            row = dict(path=ref['path'], start=ref['start'], end=ref['end'], state=state)
            if changed:
                row.update(changed=len(changed), lines=changed[:LINES])
            refs.append(row)
        states = {r['state'] for r in refs}
        if 'absent' in states:
            kind = 'source_added' if side == 'new' else 'source_removed'
        elif states == {'same'}:
            kind = 'kept'
        else:
            kind = 'newly_cited' if side == 'new' else 'no_longer_cited'
        rows.append(dict(answer=claim['answer'], kind=kind, citations=refs))
    return rows


def _calls(sites, files):
    """Each static call as its file, rule and the words on its line. Line numbers move."""
    rows = Counter()
    where = {}
    for s in sites:
        text = files[s['path']][1].split('\n')[s['line']-1].strip()
        key = (s['path'], s['rule'], text)
        rows[key] += 1
        where.setdefault(key, s['line'])
    return rows, where


def _added(question, old_sites, new_sites, old_files, new_files, answer):
    before, _ = _calls(old_sites.get(question, ()), old_files)
    after, where = _calls(new_sites.get(question, ()), new_files)
    cited = {(r['path'], n) for c in answer['claims'] for r in c['citations']
             for n in range(r['start'], r['end']+1)}
    added = [dict(path=path, line=where[path, rule, text], rule=rule, text=text[:200],
                  cited=(path, where[path, rule, text]) in cited)
             for (path, rule, text), n in (after - before).items()]
    # Uncited calls in the project's own code first.
    added.sort(key=lambda r: (r['cited'], not _own(r['path']), r['path'], r['line']))
    return dict(added=len(added), removed=sum((before - after).values()),
                uncited=sum(not r['cited'] for r in added), examples=added[:LINES])


def _ran(report):
    return [dict(name=r['name'], enabled=r['enabled'], files=r['files']) for r in report.get('scanners', ())]


def _state(side):
    rows = side.get('scanners') or []
    ran = [r['name'] for r in rows if r['enabled'] and r['files']]
    off = [r['name'] for r in rows if not r['enabled']]
    text = 'static scanners that ran: ' + (', '.join(e(n) for n in ran) if ran else 'none')
    return text + (' · <b>switched off: ' + ', '.join(e(n) for n in off) + '</b>' if off else '')


def compare(old, new, old_files, new_files, old_sites=None, new_sites=None):
    a, b = old['request'], new['request']
    core.require(a['repo'] == b['repo'], 'Different repositories')
    core.require(a['commit'] != b['commit'], 'Same commit twice')
    core.require([q['id'] for q in a['questions']] == [q['id'] for q in b['questions']],
                 'Different question lists')
    old_tree, new_tree = _tree(old_files), _tree(new_files)
    rows = []
    for q, x, y in zip(b['questions'], old['answers'], new['answers'], strict=True):
        cited_old = {_norm(r['text']) for c in x['claims'] for r in c['citations']}
        cited_new = {_norm(r['text']) for c in y['claims'] for r in c['citations']}
        before = _claims(x, cited_new, new_tree, 'old')
        after = _claims(y, cited_old, old_tree, 'new')
        kinds = {c['kind'] for c in before + after}
        if kinds & {'source_added', 'source_removed'}:
            change = 'source_changed'
        elif x['status'] != y['status'] or kinds - {'kept'}:
            change = 'reading_differs'
        elif x['static_sites'] != y['static_sites']:
            change = 'calls_differ'
        else:
            change = 'unchanged'
        row = dict(id=q['id'], question=q['question'], change=change,
                   status=[x['status'], y['status']], result=[x['result'], y['result']],
                   static_sites=[x['static_sites'], y['static_sites']], before=before, after=after)
        if old_sites is not None and new_sites is not None and q['group'] == 'trust':
            row['calls'] = _added(q['id'], old_sites, new_sites, old_files, new_files, y)
            if change in ('unchanged', 'calls_differ'):
                row['change'] = 'calls_differ' if row['calls']['added'] or row['calls']['removed'] else 'unchanged'
        rows.append(row)
    changed = sorted(p for p in set(old_files) | set(new_files)
                     if old_files.get(p, (None,))[0] != new_files.get(p, (None,))[0])
    counts = {key: sum(r['change'] == key for r in rows)
              for key in ('source_changed', 'reading_differs', 'calls_differ', 'unchanged')}
    return dict(schema='software-evidence/qa-diff/1', repo=a['repo'],
                old=dict(tag=a['tag'], commit=a['commit'], agent=old['agent'], scanners=_ran(old),
                         request_sha256=a['request_sha256'], response_sha256=old['response_sha256']),
                new=dict(tag=b['tag'], commit=b['commit'], agent=new['agent'], scanners=_ran(new),
                         request_sha256=b['request_sha256'], response_sha256=new['response_sha256']),
                counts=counts, files_changed=len(changed), changed_examples=changed[:20], questions=rows)


TITLE = {'source_changed': 'Quoted code changed', 'reading_differs': 'Same code, described differently',
         'calls_differ': 'New or removed code of this kind', 'unchanged': 'Unchanged'}
WORDS = {'source_added': 'Quotes code that is new', 'newly_cited': 'Code existed before, newly quoted',
         'source_removed': 'Quotes code that is gone', 'no_longer_cited': 'Code still exists, no longer quoted',
         'kept': 'Same quoted code'}


def render(diff, home=None):
    base = 'https://github.com/' + diff['repo']
    old, new = diff['old'], diff['new']

    def name(side):
        return e(side['tag'] or side['commit'][:12])
    root = home[:-len('index.html')] + '../' if home else None
    tones = {'source_changed': 'warn', 'reading_differs': 'vio', 'calls_differ': 'rose', 'unchanged': 'ok'}
    marks = {'source_changed': 'file-code', 'reading_differs': 'message-square-text', 'calls_differ': 'scan-search',
             'unchanged': 'circle-check'}
    html = []
    if home:
        html.append(f'<p class="crumb"><a href="{e(home)}">All source reviews</a> / {e(diff["repo"])} / '
                    f'{name(old)} → {name(new)}</p>')
    html.append(f'<header class="card head" id="overview"><div class="row nw">{shell.tile("git-compare-arrows")}<div>'
                f'<h1>{e(diff["repo"])} <span class="chip">{name(old)} → {name(new)}</span></h1>'
                f'<p class="small mute">What changed between two reviewed versions · '
                f'{_count(diff["files_changed"], "file")} differ between the two versions · '
                f'read by {source(old["agent"])}, then {source(new["agent"])}</p></div></div><div class="row acts">'
                f'<a class="btn" rel="noreferrer" href="{base}/compare/{old["commit"]}...{new["commit"]}">'
                f'{shell.icon("code")}Source changes</a>'
                f'<a class="btn primary" href="diff.json">{shell.icon("download")}Full data</a></div></header>'
                f'<p class="small mute" style="margin-top:10px">{name(old)} · {_state(old)}.<br>{name(new)} · {_state(new)}.</p>'
                '<section class="sec"><h2>Questions by kind of change</h2><p class="help">Each of the '
                f'{len(diff["questions"])} questions falls into one group. The groups are explained below.</p>'
                '<div class="grid g4">')
    for key in ('source_changed', 'reading_differs', 'calls_differ', 'unchanged'):
        html.append(f'<div class="card stat">{shell.tile(marks[key], tones[key])}<div><b>{diff["counts"][key]}</b>'
                    f'<span>{TITLE[key]}</span></div></div>')
    html.append('</div></section>')
    html.append('<nav class="card lead"><h2>How to read this</h2><p class="note">This page compares what was found in two '
                'versions. Statements carry the label of the AI scanner or person who wrote them, and call sites found without AI carry the Static scanner label. <strong>Quoted code changed</strong> means a quoted line exists in only '
                'one version. Such lines are shown with + or -. <strong>Same code, described differently</strong> '
                'means the code is the same and only the choice of quotes changed. '
                '<strong>New or removed code of this kind</strong> comes from the static scanners, not from an '
                'AI scanner, and exists only for languages a static scanner covers. None of this proves that the '
                'program behaves differently. A renamed file counts as entirely new.</p></nav>')
    def weight(row):
        # Most change first: lines that differ in quoted passages plus new calls nobody quoted.
        lines = sum(r.get('changed', 0) for side in ('before', 'after') for c in row[side] for r in c['citations'])
        return row['change'] == 'unchanged', -(lines + row.get('calls', {}).get('uncited', 0))
    ranked = sorted(enumerate(diff['questions'], 1), key=lambda x: weight(x[1]))
    changed = [(i, row) for i, row in ranked if row['change'] != 'unchanged']
    if changed:
        html.append('<section class="sec" id="glance"><h2>What changed</h2><p class="help">The questions with '
                    'changes, most change first. Each links to its details.</p><div class="card pad"><ul style="margin:0;padding-left:1.2rem">')
        for i, row in changed:
            parts = []
            lines = sum(r.get('changed', 0) for c in row['after'] for r in c['citations'])
            gone = sum(r.get('changed', 0) for c in row['before'] for r in c['citations'])
            if lines or gone:
                parts.append(f'{_count(lines, "quoted line")} new, {gone} gone')
            calls = row.get('calls')
            if calls and (calls['added'] or calls['removed']):
                parts.append(f'{_count(calls["added"], "new call site")} in the code, {calls["uncited"]} not quoted, '
                             f'{calls["removed"]} removed')
            if row['status'][0] != row['status'][1]:
                parts.append(f'AI scanner status {row["status"][0]} → {row["status"][1]}')
            if row['change'] == 'reading_differs':
                parts.append('same code, described differently')
            label = e(row['id'].replace('-', ' ').capitalize())
            html.append(f'<li><a href="#q-{i}">{label}</a> · {e(" · ".join(parts))}</li>')
        html.append('</ul></div></section>')
    html.append('<section class="sec"><h2>Every question</h2><p class="help">One card per question, with the '
                'changed code and the statements that rest on it.</p>')
    for i, row in ranked:
        quiet = row['change'] == 'unchanged'
        html.append(f'<article id="q-{i}"><div class="status"><small>QUESTION {i:02}</small>'
                    f'<span class="badge{" quiet" if quiet else " warn"}">{TITLE[row["change"]]}</span></div>'
                    f'<h3>{e(row["question"])}</h3>')
        if row['status'][0] != row['status'][1]:
            html.append(f'<p><b>AI scanner status</b> · {e(row["status"][0])} → {e(row["status"][1])}</p>')
        if row['static_sites'][0] != row['static_sites'][1] or row.get('calls', {}).get('added'):
            html.append(f'<p class="note">Call sites in the code that do this kind of thing · {row["static_sites"][0]} → '
                        f'{row["static_sites"][1]}</p>')
        calls = row.get('calls')
        if calls and calls['added']:
            html.append(f'<section><div class="by">{SCANNER}<small>New in {name(new)} · found by a static scanner</small></div><p><b>{_count(calls["added"], "new call site")} '
                        f'in the code, {calls["uncited"]} not quoted in any statement</b> · {calls["removed"]} removed</p><ul>')
            for r in calls['examples']:
                mark = '' if not r['cited'] else ' · quoted'
                html.append(f'<li>{_source(base + "/blob/" + new["commit"] + "/", r["path"], r["line"])} · '
                            f'{e(r["rule"])}{mark}<br><code>{e(r["text"])}</code></li>')
            html.append('</ul>')
            if calls['added'] > len(calls['examples']):
                html.append(f'<p class="note">{calls["added"] - len(calls["examples"])} more are counted but not '
                            'listed. Unquoted code in the project’s own files comes first.</p>')
            html.append('</section>')
        for title, side, claims in (('After', new, row['after']), ('Before', old, row['before'])):
            shown = [c for c in claims if c['kind'] != 'kept']
            if not shown:
                continue
            html.append(f'<section><div class="by">{source(side["agent"])}<small>{title} · {name(side)}</small></div>')
            for c in shown:
                links = ', '.join(_source(f'{base}/blob/{side["commit"]}/', r['path'], r['start'], r['end'])
                                  for r in c['citations'])
                html.append(f'<p><b>{WORDS[c["kind"]]}</b> · {e(c["answer"])}<br>'
                            f'<span class="note">{links}</span></p>')
                sign = '+ ' if side is new else '- '
                for r in c['citations']:
                    if 'lines' in r:
                        more = r['changed'] - len(r['lines'])
                        html.append('<pre>' + e('\n'.join(sign + line.strip() for line in r['lines']))
                                    + (f'\n… {more} more' if more else '') + '</pre>')
            html.append('</section>')
        kept = sum(c['kind'] == 'kept' for c in row['after'])
        if kept:
            html.append(f'<p class="note">{_count(kept, "statement")} with the same quoted code in both versions.</p>')
        html.append('</article>')
    html.append('</section><section class="sec method"><h2 id="method">How this was checked</h2><p>Both reviews were first checked again against '
                'their own versions (pinned commits). This page compares what was quoted each time. '
                'An AI scanner can miss a change, and a change outside the quoted code is invisible here. '
                'This is not a security assessment.</p></section>')
    return shell.page('Release comparison · ' + diff['repo'], ''.join(html), home=root, active='reviews',
                      css=REVIEW_STYLE)
