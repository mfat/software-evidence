"""Offline, script-free report. Untrusted source and agent text stay inert."""
from collections import defaultdict
from urllib.parse import quote

from .render import e

# Page wording is for a person deciding whether to trust a project, not for its developers.
LABEL = {'coverage_gap': 'Reader unsure', 'needs_review': 'Needs a look', 'citations_matched': 'Quotes confirmed',
         'rejected': 'Quote not found', 'no_search_hits': 'Nothing found'}
FLAG = {'Reader unsure': 'The reader was unsure', 'Empty search scope': 'A search covered no files',
        'Files skipped': 'Some files could not be read',
        'Missing or invalid support': 'A quote was not found in the code'}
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
header pre{background:#0a212f;color:#e8f3f7;border:1px solid #416071}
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
.glance{padding:1.1rem 1.4rem;border:1px solid #dbe0e8;border-radius:12px;background:#fff;margin:.8rem 0}
.glance h2{margin:0;font-size:1.18rem}.glance h3{font-size:1rem;margin:1rem 0 .2rem}
.glance ul{margin:.2rem 0;padding-left:1.2rem}.glance li{margin:.3rem 0}
.ok,.solo{font-size:.78rem;border-radius:4px;padding:.05rem .35rem;background:#e4f3ea;color:#1c5a33}
.solo{background:#eef0f6;color:#44506b}
.second{margin:.5rem 0;padding:.45rem .75rem;border-left:3px solid #6b6fb3;background:#f3f3fb;font-size:.93rem}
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

    def _line(self, path, line):
        # Link unquoted lines to the pinned source without showing extra code.
        match = self.lines.get((path, line))
        if not match:
            return _source(self.base, path, line)
        return f'<a href="#src-{match[0]}" title="{e(path)}">line {line}</a>'

    def branches(self, refs):
        """Say in plain words which condition guards the quoted code and where it goes next."""
        seen = set()
        rows = []
        for ref in refs:
            path = ref['path']
            for n in range(ref['start'], ref['end']+1):
                for b in self.context.get((path, n), ()):
                    if (path, b) in seen:
                        continue
                    seen.add((path, b))
                    match = self.lines.get((path, b.header))
                    where = self._line(path, b.header)
                    if match and match[1] and len(match[1]) <= 100:
                        row = ('Runs only when this is false' if b.arm == 'else' else 'Runs only under')
                        row += ' <code>' + e(match[1]) + '</code> (' + where + ')'
                    else:
                        row = ('Runs only when the condition is false at ' if b.arm == 'else'
                               else 'Runs only under the condition at ') + where
                    if b.exit:
                        row += f' · then stops ({e(b.exit[1].lower())}) at ' + self._line(path, b.exit[0])
                    elif b.after:
                        # A branch that does not stop is easy to overlook.
                        row += ' · then carries on at ' + self._line(path, b.after)
                    else:
                        row += ' · then carries on'
                    rows.append(row)
        if not rows:
            return ''
        extra = ''
        if len(rows) > 3:
            extra = (f'<details><summary>{_count(len(rows)-3, "more condition")}</summary>'
                     + '<br>'.join(rows[3:]) + '</details>')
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
                related = '<small>Also used by statements ' + links + '</small>'
            blocks.append(f'<div class="source" id="src-{number}"><strong>S{number}</strong> · '
                          f'{link}<pre>{e(ref["text"])}</pre>{related}</div>')
        result = ''
        if blocks:
            result = ('<details><summary>Show the quoted code · ' + _count(len(blocks), 'passage') +
                      '</summary>' + ''.join(blocks) + '</details>')
        if shared:
            result += '<p class="note">Same code as · ' + ' &nbsp; '.join(shared) + '</p>'
        return result


def _outside(a):
    return sum(s['outside_citations'] for s in a['searches']), a['outside_sites']


def _own(a):
    """Uncited matches in files that look like the project's own code."""
    return sum(s.get('outside_own_files', 0) for s in a['searches']) + a.get('outside_own_sites', 0)


def _searches(i, q, a, base):
    patterns, sites = _outside(a)
    title = 'Searches the tool ran'
    if patterns or sites:
        title = f'Related code not quoted · {_count(patterns, "search")} · {_count(sites, "place")} in the code'
    html = [f'<details class="check"><summary>{title}</summary>',
            f'<p id="checks-{i}">The tool looked for: {e(q["evidence"])}</p>']
    if a['static_sites']:
        html.append(f'<strong>{_count(a["static_sites"], "place")} in the code of this kind · {sites} not quoted</strong>')
        html.append('<p>Examples not quoted</p>' if sites else '<p>Examples, all quoted</p>')
        html.append('<ul>')
        for site in a['examples']:
            html.append(f'<li>{e(site["rule"])} · {_source(base, site["path"], site["line"])}</li>')
        html.append('</ul>')
    html.append('<strong>Word searches</strong><ul>')
    for s in sorted(a['searches'], key=lambda s: not s['outside_citations']):
        links = ', '.join(_source(base, x['path'], x['line']) for x in s['examples'])
        mark = '<b>Not quoted</b> · ' if s['outside_citations'] else ''
        who = 'by the reader' if s['origin'] == 'agent' else 'by the tool'
        html.append(f'<li>{mark}<code>{e(s["pattern"])}</code> {who} in '
                    f'{e(", ".join(s["paths"]))} · found in {s["matching_files"]} of {s["files"]} files {links}</li>')
    html.append('</ul><small>Up to five examples each. A search can find both quoted and unquoted code. '
                'A dot means the whole project.</small></details>')
    return ''.join(html)


def _meaning(claim):
    if 'reviewer' not in claim:
        return '<div class="note">Not checked by a reviewer yet</div>'
    rows = [(claim.get('first_verdict', claim['meaning']), claim)] + [
        (r['verdict'], r) for r in claim.get('more_reviews', ())]
    html = []
    for verdict, r in rows:
        who = r['reviewer'] + (f' ({r["reviewer_kind"]})' if 'reviewer_kind' in r else '')
        mark = 'b' if verdict != 'supported' else 'span'
        html.append(f'<div class="note"><{mark}>{e(verdict)} according to {e(who)}</{mark}> · {e(r["reason"])}</div>')
    return ''.join(html)


def _card(i, q, a, evidence, second=None):
    anchor = f' id="{q["id"]}"' if q['group'] != 'custom' else ''
    html = [f'<article id="q-{i}"><div class="status"{anchor}><small>QUESTION {i:02}</small>'
            f'<span class="badge">{LABEL[a["result"]]}</span>']
    if any(_outside(a)):
        where = 'More to check' if _own(a) else 'More to check, in docs or tests only'
        html.append(f'<a class="badge warn" href="#checks-{i}">{where}</a>')
    html.append(f'</div><h3>{e(q["question"])}</h3>')
    for flag in a['flags']:
        if flag != 'Additional candidates outside cited lines' or not any(_outside(a)):
            html.append(f'<b>{e(FLAG.get(flag, flag))}</b> ')
    if a['status'] == 'not_found':
        html.append('<p>The reader found nothing. That does not prove it is absent.</p>')
    if a['rejected_claims']:
        html.append(f'<p>Left out {_count(a["rejected_claims"], "statement")} whose quotes were not found in the code.</p>')
    other = second['answers'][i-1] if second else None
    if other and other['status'] != a['status']:
        html.append(f'<p><b>Readers differ</b> · the second reader answered '
                    f'{e(other["status"].replace("_", " "))}.</p>')
    for j, claim in enumerate(a['claims'], 1):
        refs = claim['citations']
        html.append(f'<section id="claim-{i}-{j}"><small>Statement {i}.{j}</small>'
                    f'<p>{e(claim["answer"])}</p>' + _meaning(claim))
        if other:
            same = [other['claims'][k]['answer'] for k in other['overlaps'][j-1]]
            if same:
                html.append('<div class="second"><small>Second reader on the same lines</small>' + ''.join(
                    f'<p>{e(text)}</p>' for text in same) + '</div>')
            else:
                html.append('<p class="note"><b>Only this reader</b> quoted this code.</p>')
        html.append(evidence.branches(refs) + evidence.excerpts(i, j, refs) + '</section>')
    if other and other['only']:
        html.append('<div class="second"><small>Only the second reader · quotes confirmed, shown as links</small>')
        for k in other['only']:
            claim = other['claims'][k]
            links = ', '.join(_source(evidence.base, r['path'], r['start'], r['end']) for r in claim['citations'])
            html.append(f'<p>{e(claim["answer"])}<br><span class="note">{links}</span></p>')
        html.append('</div>')
    if other and other['rejected_claims']:
        html.append(f'<p class="note">Left out {_count(other["rejected_claims"], "second-reader statement")} '
                    'whose quotes were not found in the code.</p>')
    html.append(f'<p class="note"><strong>What the reader did not check</strong> · {e(a["limits"])}</p>')
    html.append(_searches(i, q, a, evidence.base))
    html.append('<small><a href="#overview">Back to top</a> · '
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
    metrics = [(counts['claims'], 'Statements with confirmed quotes'), (len(evidence.refs), 'Code passages quoted'),
               (len(extra), 'Questions with more to check'), (counts['coverage_gap'], 'Questions left unsure')]
    html = ['<div class="metrics">']
    for n, title in metrics:
        html.append(f'<div><strong>{n}</strong>{title}</div>')
    html.append('</div>')
    if counts['rejected']:
        html.append(f'<em>{_count(counts["rejected"], "answer")} with a quote that was not found in the code</em>')
    if counts['no_search_hits']:
        html.append(f'<aside>{_count(counts["no_search_hits"], "question")} where searches found nothing. '
                    'That does not prove nothing is there.</aside>')
    if 'judgments' in report:
        html.append('<p>Reviewer verdicts · ' + ' · '.join(
            f'{n} {e(key)}' for key, n in sorted(report['judgments'].items())) + '</p>')
    html.append(f'<aside>{_count(report["files"], "file")} searched · {len(report["skipped"])} could not be read</aside>')
    html.append(_people(report))
    if report['analyzer'].get('parse_failures'):
        html.append(f'<aside>{_count(report["analyzer"]["parse_failures"], "file")} the tool could not analyse</aside>')
    comparison = report.get('comparison')
    if comparison and comparison['commit'] != report['request']['commit']:
        html.append(f'<em>A newer version exists: {e(comparison["tag"])}. This page describes '
                    f'{e(report["request"]["tag"] or "an older commit")}.</em>'
                    '<details><summary>For maintainers · review the newer version</summary>'
                    '<pre>python3 -m portal qa export ' + e(report['request']['repo']) + ' --git CLONE --tag '
                    + e(comparison['tag']) + ' --out next-request.json</pre></details>')
    elif not comparison:
        html.append('<aside>Newer versions were not checked.</aside>')
    html.append('</header>' + _glance(report) + '<nav aria-label="Review priorities">')

    def links(numbers):
        return '<div class="jump">' + ''.join(
            f'<a class="warn" href="#q-{i}">{i:02} · {e(answers[i-1]["id"].replace("-", " ").capitalize())}</a>'
            for i in numbers) + '</div>'
    if pending:
        html.append('<h2>Answers that need attention</h2>' + links(pending))
    if extra:
        own = [i for i in extra if _own(answers[i-1])]
        rest = [i for i in extra if i not in own]
        html.append('<h2>More to check</h2>'
                    '<p>The tool’s own searches found related code that the reader did not quote: '
                    f'{_count(patterns, "search")} and {_count(sites, "place")} in the code.</p>' + links(own))
        if rest:
            html.append('<p class="note">Only in documentation, tests or bundled files</p>' + links(rest))
    else:
        html.append('<h2>Nothing more to check</h2><p class="note">The tool’s own searches found no related '
                    'code beyond the quotes.</p>')
    html.append('<p class="note">A confirmed quote shows that the code exists. It does not show when that code '
                'runs, or that nothing else does the same job.</p>'
                '<small><a href="#glance">Summary</a> · <a href="#questions">All questions</a> · '
                '<a href="#method">How this was checked</a> · <a href="report.json">Full data</a> · '
                '<a href="brief.json">Short data for AI agents</a></small></nav>')
    return ''.join(html)


def _glance(report):
    """The reader's statements in one place. Every line links to its evidence below."""
    req, second = report['request'], report.get('second')
    found, nothing, open_ = [], [], []
    for i, (q, a) in enumerate(zip(req['questions'], report['answers'], strict=True), 1):
        label = f'<a href="#q-{i}">{e(q["id"].replace("-", " ").capitalize())}</a>'
        if a['claims']:
            rows = []
            for j, c in enumerate(a['claims'], 1):
                mark = ''
                if c['meaning'] in ('incorrect', 'inconclusive'):
                    mark = f' <b>{e(c["meaning"])}</b>'
                elif c['meaning'] == 'supported':
                    mark = ' <span class="ok">checked</span>'
                if second and not second['answers'][i-1]['overlaps'][j-1]:
                    mark += ' <span class="solo">one reader only</span>'
                rows.append(f'<li>{e(c["answer"])} <a href="#claim-{i}-{j}">{i}.{j}</a>{mark}</li>')
            extra = ''
            if second and second['answers'][i-1]['only']:
                extra = (f'<li class="note">{_count(len(second["answers"][i-1]["only"]), "more statement")} '
                         'from the second reader only</li>')
            if a['outside_sites']:
                # A reading of a large tree is a sample. Say how much the tool saw beyond it.
                extra += (f'<li class="note">Partial · the tool found {_count(a["outside_sites"], "more place")} '
                          f'in the code that do this kind of thing, {a.get("outside_own_sites", 0)} of them in the '
                          'project’s own files</li>')
            found.append(f'<h3>{label}</h3><ul>{"".join(rows)}{extra}</ul>')
        elif a['result'] in ('no_search_hits', 'needs_review') and a['status'] == 'not_found':
            note = ''
            if _own(a):
                note = ' <b>but the tool found related code</b>'
            elif any(_outside(a)):
                note = ' <span class="solo">related text in docs or tests only</span>'
            nothing.append(label + note)
        else:
            open_.append(label + ' · ' + e(LABEL[a['result']].lower()))
    reviewed = any(c['meaning'] != 'unreviewed' for a in report['answers'] for c in a['claims'])
    state = ('Statements marked “checked” were compared with the quoted code by a named reviewer.'
             if reviewed else 'No reviewer has checked yet whether the statements are right.')
    cited = len({r['path'] for a in report['answers'] for c in a['claims'] for r in c['citations']})
    who = e(' '.join(report['agent'].values()))
    html = ['<div class="glance" id="glance"><h2>Summary</h2>',
            f'<p class="note">{who} read this version of the code and wrote the statements below. A tool then '
            f'confirmed that every line of code it quotes really exists in this version. {state} '
            f'The statements draw on {cited} of {_count(report["files"], "file")}.</p>']
    html.extend(found)
    if nothing:
        html.append('<h3>Searched, nothing found</h3><p>' + ' · '.join(nothing) +
                    '</p><p class="note">This does not prove it is absent.</p>')
    if open_:
        html.append('<h3>Not determined</h3><p>' + ' · '.join(open_) + '</p>')
    html.append('</div>')
    return ''.join(html)


def _people(report):
    rows = []
    second = report.get('second')
    if second:
        c = second['counts']
        rows.append(f'Second reader · {e(second["agent"]["name"])} {e(second["agent"]["version"])} · '
                    f'{_count(c["shared_lines"], "statement")} on code both quoted · '
                    f'{c["only_first"]} only the first · {c["only_second"]} only the second · '
                    f'{_count(c["status_differs"], "question")} answered differently')
    for r in report.get('reviewers', ()):
        rows.append(f'Reviewer · {e(r["reviewer"])}' + (f' ({e(r["kind"])})' if 'kind' in r else ''))
    return ''.join(f'<aside>{row}</aside>' for row in rows)


def render(report, context=None, home=None):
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
    if home:
        html.insert(len(html)-1, f'<p class="note"><a href="{e(home)}">All source reviews</a></p>')
    group = None
    for i, (q, a) in enumerate(zip(req['questions'], report['answers'], strict=True), 1):
        if group != q['group']:
            group = q['group']
            html.append('<h2>' + {'trust': 'Trust questions', 'behavior': 'Features and tests',
                                   'custom': 'Reviewer questions'}[group] + '</h2>')
        html.append(_card(i, q, a, evidence, report.get('second')))
    html.extend(['</div><h2 id="method">How this was checked</h2>',
                 f'<p>Reader · {e(agent["name"])} {e(agent["version"])} · Question list v1</p>',
                 f'<p>{evidence.total} citations · {evidence.total-len(evidence.refs)} repeated uses. '
                 'Exact lines were compared with Git blobs. Identical ranges share one excerpt. '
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
