"""Compare two checked reviews of one repository at different commits.

A reader cites different lines on different days. So every difference is first tested
against the source itself: was the quoted text present at the other commit or not?
"""
from . import core
from .render import e
from .qa_page import STYLE, REVIEW_STYLE, _source, _count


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


def compare(old, new, old_files, new_files):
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
        rows.append(dict(id=q['id'], question=q['question'], change=change,
                         status=[x['status'], y['status']], result=[x['result'], y['result']],
                         static_sites=[x['static_sites'], y['static_sites']], before=before, after=after))
    changed = sorted(p for p in set(old_files) | set(new_files)
                     if old_files.get(p, (None,))[0] != new_files.get(p, (None,))[0])
    counts = {key: sum(r['change'] == key for r in rows)
              for key in ('source_changed', 'reading_differs', 'calls_differ', 'unchanged')}
    return dict(schema='software-evidence/qa-diff/1', repo=a['repo'],
                old=dict(tag=a['tag'], commit=a['commit'], agent=old['agent'],
                         request_sha256=a['request_sha256'], response_sha256=old['response_sha256']),
                new=dict(tag=b['tag'], commit=b['commit'], agent=new['agent'],
                         request_sha256=b['request_sha256'], response_sha256=new['response_sha256']),
                counts=counts, files_changed=len(changed), changed_examples=changed[:20], questions=rows)


TITLE = {'source_changed': 'Source changed', 'reading_differs': 'Same source, reading differs',
         'calls_differ': 'Call count differs', 'unchanged': 'Unchanged'}
WORDS = {'source_added': 'Cites lines that are new', 'newly_cited': 'Lines existed before, newly cited',
         'source_removed': 'Cites lines that are gone', 'no_longer_cited': 'Lines still exist, no longer cited',
         'kept': 'Same evidence'}


def render(diff):
    base = 'https://github.com/' + diff['repo']
    old, new = diff['old'], diff['new']

    def name(side):
        return e(side['tag'] or side['commit'][:12])
    html = ['<!doctype html><html lang="en"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
            f'<title>Release comparison · {e(diff["repo"])}</title><style>{STYLE}{REVIEW_STYLE}</style><main>',
            '<header id="overview"><small class="eyebrow">Software Evidence / Release comparison</small>',
            f'<h1>{e(diff["repo"])}</h1><a href="{base}/compare/{old["commit"]}...{new["commit"]}">'
            f'{name(old)} → {name(new)}</a><div class="metrics">']
    for key in ('source_changed', 'reading_differs', 'calls_differ', 'unchanged'):
        html.append(f'<div><strong>{diff["counts"][key]}</strong>{TITLE[key]}</div>')
    html.append(f'</div><aside>{_count(diff["files_changed"], "file")} differ between the two commits · '
                f'readers {e(old["agent"]["name"])} {e(old["agent"]["version"])} → '
                f'{e(new["agent"]["name"])} {e(new["agent"]["version"])}</aside></header>')
    html.append('<nav><h2>How to read this</h2><p class="note">Each quoted passage was looked up in the '
                'other commit, in the file of the same path. <strong>Source changed</strong> means some quoted '
                'lines exist in only one of the two commits. Those lines are shown with + or -. '
                '<strong>Reading differs</strong> means every quoted line exists in both and only one '
                'reader run cited it. Neither proves a change in behavior. Lines are compared by their '
                'words, ignoring indentation and order. A renamed file reads as entirely new.</p>'
                '<small><a href="diff.json">JSON</a></small></nav>')
    order = ('source_changed', 'reading_differs', 'calls_differ', 'unchanged')
    for i, row in sorted(enumerate(diff['questions'], 1), key=lambda x: order.index(x[1]['change'])):
        quiet = row['change'] == 'unchanged'
        html.append(f'<article id="q-{i}"><div class="status"><small>QUESTION {i:02}</small>'
                    f'<span class="badge{"" if quiet else " warn"}">{TITLE[row["change"]]}</span></div>'
                    f'<h3>{e(row["question"])}</h3>')
        if row['status'][0] != row['status'][1]:
            html.append(f'<p><b>Reader status</b> · {e(row["status"][0])} → {e(row["status"][1])}</p>')
        if row['static_sites'][0] != row['static_sites'][1]:
            html.append(f'<p class="note">Static calls found by the tool · {row["static_sites"][0]} → '
                        f'{row["static_sites"][1]}</p>')
        for title, side, claims in (('After', new, row['after']), ('Before', old, row['before'])):
            shown = [c for c in claims if c['kind'] != 'kept']
            if not shown:
                continue
            html.append(f'<section><small>{title} · {name(side)}</small>')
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
            html.append(f'<p class="note">{_count(kept, "claim")} with the same evidence in both.</p>')
        html.append('</article>')
    html.append('<h2 id="method">How this was checked</h2><p>Both reviews were replayed against their '
                'pinned commits first. This page compares what two reader runs cited. A reader can miss '
                'a change, and a change outside the cited lines is invisible here. '
                'This is not a vulnerability assessment.</p></main></html>')
    return ''.join(html)
