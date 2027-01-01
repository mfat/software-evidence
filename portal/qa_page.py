"""Offline, script-free report. Untrusted source and agent text stay inert."""
from collections import defaultdict
from urllib.parse import quote

from .render import e

LABEL = {'coverage_gap': 'Coverage gap', 'needs_review': 'Needs review', 'citations_matched': 'Quotes match',
         'rejected': 'Rejected support', 'no_search_hits': 'No literal hits'}
STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f6f9;color:#162840;font:16px/1.55 system-ui}
main{max-width:920px;margin:auto;padding:2rem 1rem 5rem;overflow-wrap:anywhere}
h1,h2,h3,p{margin:.5em 0}h1{line-height:1.1}h2{font-size:1.35rem;margin-top:2rem}
h3{font-size:1.08rem}a{color:#145aba}article,header{padding:1.25rem;background:white;
border:1px solid #dbe0e8;border-radius:12px;margin:.8rem 0}header{border-top:5px solid #205ca7}
aside,small{color:#516179}summary{cursor:pointer;font-weight:600}summary:focus-visible{outline:3px solid}
details{margin:.75rem 0}pre{padding:.85rem;background:#edf2f8;white-space:pre-wrap;tab-size:4}
b{color:#8b4400}code,pre{font-size:.9rem}li{margin:.25rem 0}hr{border:0;border-top:1px solid #ddd}
@media print{body{background:white}details>*{display:block}article{break-inside:avoid}}
"""


def _source(base, path, line, end=None):
    href = base + quote(path, safe='/') + '#L' + str(line)
    if end is not None:
        href += '-L' + str(end)
    return f'<a rel="noreferrer" href="{href}">{e(path)} L{line}' + (
        f'–{end}' if end is not None else '') + '</a>'


REVIEW_STYLE = """
body{background:#f3f6f8;color:#172d3d}
main{max-width:1030px;padding-top:1.4rem}
header{background:#102e40;color:white;border:none;padding:1.6rem 1.8rem}
header a,header small{color:#afe7df}header aside{color:#c7d8e0}
header h1{font-size:clamp(1.55rem,4vw,2.35rem);margin:.3em 0}
header em{font-style:normal;color:#ffcf8d;font-weight:650}
a{text-underline-offset:3px}a:hover{text-decoration-thickness:2px}
.eyebrow{font-size:.75rem;letter-spacing:.12em;font-weight:700;text-transform:uppercase}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:1em;border-block:1px solid #416071;
padding:.8rem 0;margin:1.2rem 0 .8rem;font-size:.9rem;color:#dbeaf2}
.metrics strong{display:block;color:white;font-size:1.8rem;line-height:1.15}
nav{padding:1.1rem 1.4rem;border:1px solid #dbe0e8;border-radius:12px;background:#fff}
nav h2{margin:0;font-size:1.18rem}.jump+h2{margin-top:1.2rem}
.jump{display:flex;flex-wrap:wrap;gap:.45rem;margin-top:.65rem}
.jump a,.badge{font-size:.87rem;border-radius:5px;background:#e8f2f4;color:#155368;
padding:.2rem .5rem;font-weight:650}
.jump a{text-decoration:none}.jump a:hover{text-decoration:underline}
.warn,.jump a.warn{color:#814212;background:#fff1db}
.status{display:flex;flex-wrap:wrap;align-items:center;gap:.55rem}
h3{font-size:1.23rem;line-height:1.35}
article{padding:1.4rem}article:target,section:target,.source:target,.check p:target{
outline:3px solid #16847e;outline-offset:3px}
[id]{scroll-margin-top:1.25rem}
section{padding:.95rem 0;border-top:1px solid #dde6ec}
section p{margin:.2em 0 .5em}section details{margin-bottom:0}
section summary{color:#145aba;font-size:.93rem}
.branch{padding:.45rem .75rem;margin:.55rem 0;background:#eff7f6;border-left:3px solid #23837d;
color:#214844;font-size:.9rem}
.branch code{font-weight:600}.branch a{color:#0e5a69}
.note{font-size:.91rem;color:#41596a}
.source{margin:.75em 0;padding:.3em}.source pre{margin:.3em 0}
.check{border-top:1px solid #dde6ec;padding-top:.9rem}
.check li{margin:.4rem 0}.check ul{padding-left:1.2rem}
:focus-visible{outline:3px solid #c96b13;outline-offset:2px}
@media(max-width:650px){main{padding:.5rem .7rem 3rem}header,nav,article{padding:1rem}
.metrics{grid-template-columns:repeat(2,1fr)}.metrics strong{font-size:1.5rem}h3{font-size:1.08rem}}
"""


def _key(ref):
    return ref['path'], ref['blob'], ref['start'], ref['end']


def _count(n, noun):
    return f'{n} {noun}' + ('' if n == 1 else 's')


class Evidence:
    """One source block per exact range. Claim numbers are positional, even for identical prose."""

    def __init__(self, answers, base, context):
        self.base = base
        self.context = context
        self.refs = {}
        self.users = defaultdict(list)
        self.lines = {}
        self.total = 0
        for i, answer in enumerate(answers, 1):
            for j, claim in enumerate(answer['claims'], 1):
                for ref in claim['citations']:
                    key = _key(ref)
                    self.total += 1
                    if key not in self.refs:
                        number = len(self.refs)+1
                        self.refs[key] = number
                        for line, text in enumerate(ref['text'].split('\n'), ref['start']):
                            self.lines.setdefault((ref['path'], line), (number, text.strip()))
                    if (i, j) not in self.users[key]:
                        self.users[key].append((i, j))

    def _landmark(self, path, line, label):
        # Link uncited landmarks to pinned Git without disclosing extra source.
        match = self.lines.get((path, line))
        if not match:
            return label + ' ' + _source(self.base, path, line)
        number, _ = match
        return f'<a href="#src-{number}" title="{e(path)}">{label} L{line}</a>'

    def branches(self, refs):
        seen = set()
        rows = []
        for ref in refs:
            path = ref['path']
            for n in range(ref['start'], ref['end']+1):
                for b in self.context.get((path, n), ()):
                    if (path, b) in seen:
                        continue
                    seen.add((path, b))
                    label = 'Else for' if b.arm == 'else' else 'Branch'
                    row = self._landmark(path, b.header, label)
                    match = self.lines.get((path, b.header))
                    if match and match[1] and len(match[1]) <= 100:
                        row += ' <code>' + e(match[1]) + '</code>'
                    if b.exit:
                        row += ' · ' + self._landmark(path, *b.exit)
                    if b.after:
                        row += ' · ' + self._landmark(path, b.after, 'After conditional')
                    rows.append(row)
        if not rows:
            return ''
        extra = ''
        if len(rows) > 3:
            extra = f'<details><summary>{len(rows)-3} more branches</summary>' + '<br>'.join(rows[3:]) + '</details>'
        return '<div class="branch">' + '<br>'.join(rows[:3]) + extra + '</div>'

    def excerpts(self, i, j, refs):
        blocks, shared = [], []
        unique = {_key(r): r for r in refs}
        for key, ref in unique.items():
            number = self.refs[key]
            users = self.users[key]
            if users[0] != (i, j):
                shared.append(f'<a class="reuse" href="#src-{number}" title="{e(ref["path"])}">'
                              f'S{number} · L{ref["start"]}–{ref["end"]}</a>')
                continue
            link = _source(self.base, ref['path'], ref['start'], ref['end'])
            related = ''
            if len(users) > 1:
                links = ', '.join(f'<a href="#claim-{q}-{c}">{q}.{c}</a>' for q, c in users)
                related = '<small>Used by claims ' + links + '</small>'
            blocks.append(f'<div class="source" id="src-{number}"><strong>S{number}</strong> · '
                          f'{link}<pre>{e(ref["text"])}</pre>{related}</div>')
        result = ''
        if blocks:
            result = ('<details><summary>Matched source lines · ' + _count(len(blocks), 'excerpt') +
                      '</summary>' + ''.join(blocks) + '</details>')
        if shared:
            result += '<p class="note">Shared source · ' + ' &nbsp; '.join(shared) + '</p>'
        return result


def _outside(a):
    return sum(s['outside_citations'] for s in a['searches']), a['outside_sites']


def _searches(i, q, a, base):
    patterns, sites = _outside(a)
    title = 'Searches and static calls'
    if patterns or sites:
        title = f'Outside citations · {_count(patterns, "search pattern")} · {_count(sites, "call")}'
    html = [f'<details class="check"><summary>{title}</summary>',
            f'<p id="checks-{i}">{e(q["evidence"])}</p>']
    if a['static_sites']:
        html.append(f'<strong>{_count(a["static_sites"], "static call")} · {sites} outside citations</strong>')
        html.append('<p>Examples outside citations</p>' if sites else '<p>Examples in citations</p>')
        html.append('<ul>')
        for site in a['examples']:
            html.append(f'<li>{e(site["rule"])} · {_source(base, site["path"], site["line"])}</li>')
        html.append('</ul>')
    html.append('<strong>Literal searches</strong><ul>')
    for s in sorted(a['searches'], key=lambda s: not s['outside_citations']):
        links = ', '.join(_source(base, x['path'], x['line']) for x in s['examples'])
        mark = '<b>Outside citations</b> · ' if s['outside_citations'] else ''
        html.append(f'<li>{mark}{e(s["origin"])} · <code>{e(s["pattern"])}</code> in '
                    f'{e(", ".join(s["paths"]))} · {s["matching_files"]}/{s["files"]} files {links}</li>')
    html.append('</ul><small>Up to five examples per list. A search can include both cited and uncited hits.</small></details>')
    return ''.join(html)


def _card(i, q, a, evidence):
    anchor = f' id="{q["id"]}"' if q['group'] != 'custom' else ''
    html = [f'<article id="q-{i}"><div class="status"{anchor}><small>QUESTION {i:02}</small>'
            f'<span class="badge">{LABEL[a["result"]]}</span>']
    if any(_outside(a)):
        html.append(f'<a class="badge warn" href="#checks-{i}">Extra matches</a>')
    html.append(f'</div><h3>{e(q["question"])}</h3>')
    for flag in a['flags']:
        if flag != 'Additional candidates outside cited lines' or not any(_outside(a)):
            html.append(f'<b>{e(flag)}</b> ')
    if a['status'] == 'not_found':
        html.append('<p>The reader reported no finding. Absence remains unproven.</p>')
    if a['rejected_claims']:
        html.append(f'<p>Withheld {a["rejected_claims"]} claims with missing or mismatched quotes.</p>')
    for j, claim in enumerate(a['claims'], 1):
        meaning = 'meaning unreviewed'
        if 'reviewer' in claim:
            meaning = f'{claim["meaning"]} according to {claim["reviewer"]} · {claim["reason"]}'
        refs = claim['citations']
        html.append(f'<section id="claim-{i}-{j}"><small>Claim {i}.{j}</small>'
                    f'<p>{e(claim["answer"])}</p><div class="note">{e(meaning)}</div>'
                    + evidence.branches(refs) + evidence.excerpts(i, j, refs) + '</section>')
    html.append(f'<p class="note"><strong>Reader limits</strong> · {e(a["limits"])}</p>')
    html.append(_searches(i, q, a, evidence.base))
    html.append('<small><a href="#overview">Back to overview</a> · '
                '<a href="#method">How to repeat this check</a></small></article>')
    return ''.join(html)


def _overview(report, evidence):
    answers = report['answers']
    counts = report['counts']
    extra = [i for i, a in enumerate(answers, 1) if any(_outside(a))]
    sites = sum(a['outside_sites'] for a in answers)
    patterns = sum(_outside(a)[0] for a in answers)
    pending = [i for i, a in enumerate(answers, 1)
               if a['result'] in ('rejected', 'coverage_gap')
               or any(flag != 'Additional candidates outside cited lines' for flag in a['flags'])
               or any(c['meaning'] in ('incorrect', 'inconclusive') for c in a['claims'])]
    metrics = [(counts['claims'], 'Claims with exact quotes'), (len(evidence.refs), 'Distinct excerpts'),
               (len(extra), 'Questions with extra matches'), (counts['coverage_gap'], 'Marked unsure')]
    html = ['<div class="metrics">']
    for n, title in metrics:
        html.append(f'<div><strong>{n}</strong>{title}</div>')
    html.append('</div>')
    if counts['rejected']:
        html.append(f'<em>Rejected answers · {counts["rejected"]}</em>')
    if counts['no_search_hits']:
        html.append(f'<aside>{_count(counts["no_search_hits"], "question")} with no literal hits · '
                    'absence remains unproven</aside>')
    if 'judgments' in report:
        html.append('<p>Reviewer judgments · ' + ' · '.join(
            f'{n} {e(key)}' for key, n in sorted(report['judgments'].items())) + '</p>')
    html.append(f'<aside>{evidence.total} citations · {evidence.total-len(evidence.refs)} repeated uses · '
                f'{report["files"]} files searched · {len(report["skipped"])} skipped</aside>')
    if report['analyzer'].get('parse_failures'):
        html.append(f'<em>Parser failures · {report["analyzer"]["parse_failures"]}</em>')
    comparison = report.get('comparison')
    if comparison and comparison['commit'] != report['request']['commit']:
        html.append('<em>Review needed · supplied release differs</em><pre>python3 -m portal qa export '
                    + e(report['request']['repo']) + ' --git CLONE --tag ' + e(comparison['tag']) +
                    ' --out next-request.json</pre>')
    elif not comparison:
        html.append('<aside>Newer releases were not checked.</aside>')
    html.append('</header><nav aria-label="Review priorities">')

    def links(numbers):
        return '<div class="jump">' + ''.join(
            f'<a class="warn" href="#q-{i}">{i:02} · {e(answers[i-1]["id"].replace("-", " ").capitalize())}</a>'
            for i in numbers) + '</div>'
    if pending:
        html.append('<h2>Check answers and coverage</h2>' + links(pending))
    if extra:
        html.append('<h2>Matches outside citations</h2>'
                    f'<p>{_count(patterns, "search pattern")} with additional hits · '
                    f'{_count(sites, "static call")} outside quoted lines</p>' + links(extra))
    else:
        html.append('<h2>No matches outside citations</h2>')
    html.append('<p class="note">Check each interpretation. Matching text alone cannot establish '
                'meaning, execution or completeness.</p>'
                '<small><a href="#questions">All questions</a> · <a href="#method">Method</a> · '
                '<a href="report.json">JSON</a></small></nav>')
    return ''.join(html)


def render(report, context=None):
    req = report['request']
    base = 'https://github.com/' + req['repo']
    commit = req['commit']
    agent = report['agent']
    tag = req['tag'] or 'Commit only'
    evidence = Evidence(report['answers'], base + '/blob/' + commit + '/', context or {})
    html = ['<!doctype html><html lang="en"><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
            f'<title>Source review · {e(req["repo"])}</title><style>{STYLE}{REVIEW_STYLE}</style><main>',
            '<header id="overview"><small class="eyebrow">Software Evidence / Source review</small>',
            f'<h1>{e(req["repo"])}</h1><a href="{base}/tree/{commit}">{e(tag)} · {commit}</a>',
            _overview(report, evidence), '<div id="questions">']
    group = None
    for i, (q, a) in enumerate(zip(req['questions'], report['answers'], strict=True), 1):
        if group != q['group']:
            group = q['group']
            html.append('<h2>' + {'trust': 'Trust questions', 'behavior': 'Features and tests',
                                   'custom': 'Reviewer questions'}[group] + '</h2>')
        html.append(_card(i, q, a, evidence))
    html.extend(['</div><h2 id="method">How this was checked</h2>',
                 f'<p>Reader · {e(agent["name"])} {e(agent["version"])} · Question list v1</p>',
                 '<p>Exact lines were compared with Git blobs. Identical ranges share one excerpt. '
                 'Case-insensitive literal searches cover readable UTF-8 files, including tests, '
                 'documentation and bundled code. Counts of patterns and calls are per question.</p>',
                 '<p>Branch links mark syntax near cited lines. A statement after a conditional '
                 'may never execute. Open its source to check the control flow. '
                 'Conditions can be missing, especially in unsupported files. '
                 'This is not a vulnerability assessment.</p>',
                 '<p>Static analyzer file and call counts · ',
                 e(str(report['analyzer'])), '</p><details><summary>Skipped files</summary><ul>'])
    html.extend(f'<li>{e(x["path"])} · {e(x["reason"])}</li>' for x in report['skipped'])
    html.extend(['</ul></details><p>Use the original request, response and pinned clone.</p>',
                 '<pre>python3 -m portal qa check response.json --request request.json --git CLONE</pre>',
                 f'<small>Request SHA-256 · {req["request_sha256"]}</small></main></html>'])
    return ''.join(html)
