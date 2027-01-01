"""Offline, script-free report. Untrusted source and agent text stay inert."""
from collections import defaultdict
from urllib.parse import quote

from . import qa_reported, runtime_page, shell, tool
from .architecture import CATEGORIES
from .render import e

# Page wording is for a person deciding whether to trust a project, not for its developers.
LABEL = {'coverage_gap': 'Scanner unsure', 'needs_review': 'Needs a look', 'citations_matched': 'Quotes confirmed',
         'rejected': 'Quote not found', 'no_search_hits': 'Nothing found'}
FLAG = {'Reader unsure': 'The AI scanner was unsure', 'Empty search scope': 'A search covered no files',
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


# Shared by the review page, the comparison page and the list of reviews. Colours come from portal.shell.
REVIEW_STYLE = """
.head{padding:22px 24px}.head h1{font-size:clamp(1.45rem,3.6vw,2.1rem);display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.head h1 .chip{font-size:.8125rem;letter-spacing:0}.head .acts{margin-top:16px}.head .alert{margin-top:14px;display:block}
.head em{display:block;font-style:normal;font-weight:600;color:var(--se-amber);margin-top:10px}
.head aside,.people aside{color:var(--se-muted);font-size:.875rem;margin-top:6px}
.cols{display:grid;grid-template-columns:230px minmax(0,1fr);gap:28px;align-items:start;margin-top:36px}
.cols>div>.sec:first-child{margin-top:0}
.toc{position:sticky;top:16px;padding:12px;font-size:.875rem;max-height:calc(100vh - 32px);overflow:auto}
.toc h2{font-size:.7rem;letter-spacing:.08em;text-transform:uppercase;color:var(--se-muted);margin:10px 8px 6px}
.toc a{display:flex;align-items:center;gap:10px;padding:7px 8px;border-radius:6px;color:var(--se-ink)}
.toc a:hover{background:var(--se-soft);text-decoration:none}.toc a svg{color:var(--se-muted)}
.toc a .n{margin-left:auto;color:var(--se-muted)}
.rely b{display:block;font-size:1.7rem;line-height:1.1}.rely .stat{align-items:flex-start}
.rely strong{display:block;margin-top:2px}.rely p{font-size:.8125rem;color:var(--se-muted)}
.cover{padding:16px 20px;margin-top:16px}.cover .row{justify-content:space-between;margin-bottom:10px}
.bars{padding:14px 20px}.bars .r{display:grid;grid-template-columns:minmax(130px,200px) minmax(0,1fr) 92px;gap:14px;
align-items:center;padding:7px 0;color:var(--se-ink)}.bars .r:hover{text-decoration:none}
.bars .r span{display:flex;align-items:center;gap:10px;font-weight:600;font-size:.9rem}
.bars .r small{color:var(--se-muted);text-align:right}
.jump{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.jump a,.badge{display:inline-flex;align-items:center;font-size:.8125rem;font-weight:600;border-radius:999px;
padding:3px 10px;background:var(--se-greensoft);color:var(--se-green)}
.warn,.jump a.warn,.badge.warn{background:var(--se-ambersoft);color:var(--se-amber)}
.badge.quiet{background:var(--se-fill);color:var(--se-muted)}
article{background:var(--se-surface);border:1px solid var(--se-line);border-radius:12px;padding:20px 22px;margin:14px 0}
article h3{font-size:1.15rem;line-height:1.35;margin:10px 0 6px}
.status{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.status small{color:var(--se-muted);font-weight:600;letter-spacing:.04em;font-size:.78rem}
article section{padding:14px 0 12px;border-top:1px solid var(--se-line);margin-top:10px}
article section>small:first-child{color:var(--se-muted);font-weight:600}
article section p{margin:.25em 0 .5em}
article>small,nav.lead small{color:var(--se-muted)}
article:target,article section:target,.source:target,.check p:target{outline:2px solid var(--se-accent);outline-offset:3px}
b{color:var(--se-amber)}th b,a b,.stat b,.rely b{color:inherit}
summary{cursor:pointer;font-weight:600;color:var(--se-accent);font-size:.9rem}
details{margin:.6rem 0}
main pre{margin:.5em 0;padding:12px 14px;border-radius:8px;background:var(--se-code);color:var(--se-codeink);
white-space:pre-wrap;tab-size:4;font-size:.8125rem;line-height:1.55}
.branch{padding:8px 12px;margin:8px 0;background:var(--se-tealsoft);border-left:3px solid var(--se-teal);
border-radius:0 6px 6px 0;font-size:.875rem}.branch code{font-weight:600}
.note{font-size:.9rem;color:var(--se-muted)}
.src{display:inline-flex;align-items:center;gap:5px;font-size:.75rem;font-weight:700;border-radius:6px;padding:2px 8px;
background:var(--se-fill);color:var(--se-muted);white-space:nowrap;vertical-align:middle}
.src.ai{background:var(--se-viosoft);color:var(--se-vio)}.src.scan{background:var(--se-tealsoft);color:var(--se-teal)}
.src.person{background:var(--se-greensoft);color:var(--se-green)}.src.tool{background:var(--se-accentsoft);color:var(--se-accent)}
.by{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:4px}
.by small{color:var(--se-muted);font-weight:600}
.scanrow{margin:.5rem 0;padding:8px 12px;border-left:3px solid var(--se-teal);background:var(--se-tealsoft);
border-radius:0 6px 6px 0;font-size:.875rem}.scanrow ul{margin:.3rem 0 0;padding-left:1.1rem}
.legend{padding:16px 20px;margin-top:16px}.legend dl{display:grid;grid-template-columns:max-content minmax(0,1fr);
gap:8px 14px;margin:10px 0 0;font-size:.9rem}.legend dd{margin:0;color:var(--se-muted)}
@media(max-width:650px){.legend dl{grid-template-columns:minmax(0,1fr)}.legend dd{margin-bottom:6px}}
.glance{padding:6px 20px}.glance>summary{padding:10px 0;font-size:1rem}
.glance h3{font-size:1rem;margin:1rem 0 .2rem}.glance ul{margin:.2rem 0;padding-left:1.2rem}.glance li{margin:.35rem 0}
.ok,.solo{font-size:.75rem;font-weight:600;border-radius:999px;padding:1px 8px;background:var(--se-greensoft);color:var(--se-green)}
.solo{background:var(--se-fill);color:var(--se-muted)}
.second{margin:.5rem 0;padding:8px 12px;border-left:3px solid var(--se-vio);background:var(--se-viosoft);
border-radius:0 6px 6px 0;font-size:.93rem}.second small{color:var(--se-vio);font-weight:600}
.source{margin:.75em 0;padding:.3em}.source small{color:var(--se-muted)}
.check{border-top:1px solid var(--se-line);padding-top:.8rem}.check li{margin:.4rem 0}.check ul{padding-left:1.2rem}
.check small{color:var(--se-muted)}
nav.lead{padding:18px 20px;margin-top:16px}nav.lead h2{font-size:1.1rem}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:16px}
.metrics div{padding:14px 16px;border:1px solid var(--se-line);border-radius:10px;background:var(--se-surface);
font-size:.875rem;color:var(--se-muted)}.metrics strong{display:block;font-size:1.6rem;line-height:1.15;color:var(--se-ink)}
.method p{margin:.5em 0;max-width:820px}.method ul{padding-left:1.2rem}
@media(max-width:900px){.cols{grid-template-columns:minmax(0,1fr)}.toc{display:none}}
@media(max-width:650px){.head,article{padding:16px}.bars .r{grid-template-columns:minmax(0,1fr) 84px}
.bars .r span{grid-column:1/-1}}
@media print{details>*{display:block}article{break-inside:avoid}.toc{display:none}}
"""

# icon and colour per standard question
TOPIC = {'network': ('globe', ''), 'listening': ('plug', ''), 'telemetry': ('activity', 'vio'),
         'updates': ('refresh-cw', 'teal'), 'secrets-store': ('key-round', 'vio'),
         'secrets-flow': ('key-round', 'vio'), 'processes': ('terminal', 'rose'), 'shell': ('terminal', 'rose'),
         'files': ('folder-open', 'rose'), 'install': ('hard-drive-download', 'teal'),
         'privileges': ('shield-alert', 'warn'), 'dynamic-code': ('code', 'warn'),
         'dependencies': ('boxes', 'teal'), 'weakened-checks': ('unplug', 'warn'),
         'personal-data': ('eye', 'vio')}


def who(agent):
    return f'{agent["name"]} {agent["version"]}'


def is_ai(agent):
    """Whoever wrote the statements is an AI scanner unless it declared itself a person."""
    return agent.get('kind', 'model') not in ('human', 'none')


def nobody(agent):
    """True for a review with static scanners only: no AI scanner and no person wrote statements."""
    return agent.get('kind') == 'none'


NOBODY = f'<span class="src">{shell.icon("scan-search", 14)}Static scanners only · no AI scanner ran</span>'


def _label(a, agent):
    if nobody(agent) and a['result'] == 'coverage_gap':
        return 'No statements'
    return LABEL[a['result']]


def source(agent):
    """The label every statement carries: who wrote it and whether that is an AI agent."""
    if nobody(agent):
        return NOBODY
    if is_ai(agent):
        return f'<span class="src ai">{shell.icon("bot", 14)}AI scanner · {e(who(agent))}</span>'
    return f'<span class="src person">{shell.icon("user-check", 14)}Person · {e(who(agent))}</span>'


def reviewer_source(name, kind):
    if kind == 'model':
        return f'<span class="src ai">{shell.icon("bot", 14)}AI reviewer · {e(name)}</span>'
    if kind == 'human':
        return f'<span class="src person">{shell.icon("user-check", 14)}Person · {e(name)}</span>'
    return f'<span class="src">{shell.icon("circle-help", 14)}Reviewer, kind not stated · {e(name)}</span>'


SCANNER = f'<span class="src scan">{shell.icon("scan-search", 14)}Static scanner</span>'


def noun(agent):
    return 'AI scanner' if is_ai(agent) or nobody(agent) else 'person'
TOOL = f'<span class="src tool">{shell.icon("circle-check", 14)}Tool check</span>'


def reporter_source(r):
    """The label on a reported call site: who pointed at the line and whether that is an AI agent."""
    if r['kind'] == 'human':
        return f'<span class="src person">{shell.icon("user-check", 14)}Person · {e(r["name"])}</span>'
    model = f' {e(r["version"])}, model name self-reported' if r.get('version') else ''
    return f'<span class="src ai">{shell.icon("bot", 14)}AI scanner · {e(r["name"])}{model}</span>'


def _reported(report, base):
    """Call sites an AI scanner or a person pointed at. Shown apart from what static scanners found."""
    reported = report.get('reported')
    if not reported:
        return ''
    shown, new, left = qa_reported.totals(reported)
    rows = []
    for r in reported:
        for s in r['call_sites']:
            if s['static_rules_total']:
                static = (f'{SCANNER}<br><span class="small mute">Also found this line · '
                          + ', '.join(e(rule) for rule in s['static_rules']) + '</span>')
            else:
                static = '<span class="small">No static scanner that ran found this line.</span>'
            state = ('A statement quotes this line.' if s['quoted'] else
                     '<b>No statement explains this line yet.</b>')
            note = f'<br><span class="small">{e(s["note"])}</span>' if 'note' in s else ''
            rows.append(f'<tr><th scope="row">{reporter_source(r)}</th>'
                        f'<td>{_source(base, s["path"], s["line"])}<br><span class="small mute">{e(CATEGORIES[s["category"]])}</span></td>'
                        f'<td><code>{e(s["text"].strip()[:300])}</code>{note}</td>'
                        f'<td>{static}<br><span class="small">{state}</span></td></tr>')
    out = []
    for r in reported:
        for s in r['left_out']:
            out.append(f'<li>{reporter_source(r)} · {e(s["path"])} L{s["line"]} · {e(s["reason"])}</li>')
    html = ['<section class="sec" id="reported"><h2>Call sites reported by an AI scanner or a person</h2>'
            '<p class="help">A static scanner has fixed rules and misses calls it has no rule for. Here an AI scanner '
            f'or a person pointed at such lines. {TOOL} {e(qa_reported.CHECKED)} These are counted apart from the '
            'call sites static scanners found.</p>']
    if rows:
        html.append('<div class="card scroll"><table class="tbl stack"><thead><tr><th scope="col">Reported by</th>'
                    '<th scope="col">Where · kind of call</th><th scope="col">The line</th>'
                    '<th scope="col">Static scanners · statements</th></tr></thead><tbody>'
                    + ''.join(rows) + '</tbody></table></div>')
    if out:
        html.append(f'<details><summary>{_count(left, "reported call site")} left out</summary>'
                    '<p class="small">The line is not in this version or does not read as quoted, so it is not shown above.</p>'
                    '<ul>' + ''.join(out) + '</ul></details>')
    html.append('</section>')
    return ''.join(html)


def _scanners(report):
    """(ran, switched off) scanner records. Older reports carry no list."""
    rows = report.get('scanners') or []
    return [r for r in rows if r['enabled']], [r for r in rows if not r['enabled']]


def _no_scanner(report):
    return 'scanners' in report and not any(r['enabled'] for r in report['scanners'])


def _others(report):
    return report.get('others') or ([report['second']] if report.get('second') else [])


def _topic(q):
    return TOPIC.get(q['id'], ('circle-help', ''))


def _name(q):
    return q['id'].replace('-', ' ').capitalize()


def _key(ref):
    return ref['path'], ref['blob'], ref['start'], ref['end']


def _count(n, noun):
    return f'{n:,} {noun}' + ('' if n == 1 else 'es' if noun.endswith('ch') else 's')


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
        return ('<div class="branch"><div class="by">' + SCANNER + '<small>Conditions a static scanner found around the '
                'quoted lines</small></div>' + '<br>'.join(rows[:3]) + extra + '</div>')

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
        title = f'Related code not quoted · {_count(patterns, "search")} · {_count(sites, "call site")} in the code'
    html = [f'<details class="check"><summary>{title}</summary>',
            f'<p id="checks-{i}" class="by">{SCANNER}<small>Found by the static scanners and word searches, not by an AI scanner or a person</small></p>'
            f'<p>The tool looked for: {e(q["evidence"])}</p>']
    if a['static_sites']:
        html.append(f'<strong>{_count(a["static_sites"], "call site")} in the code of this kind · {sites} not quoted</strong>')
        html.append('<p>Examples not quoted</p>' if sites else '<p>Examples, all quoted</p>')
        html.append('<ul>')
        for site in a['examples']:
            html.append(f'<li>{e(site["rule"])} · {_source(base, site["path"], site["line"])}</li>')
        html.append('</ul>')
    html.append('<strong>Word searches</strong><ul>')
    for s in sorted(a['searches'], key=lambda s: not s['outside_citations']):
        links = ', '.join(_source(base, x['path'], x['line']) for x in s['examples'])
        mark = '<b>Not quoted</b> · ' if s['outside_citations'] else ''
        who = 'by the statement author' if s['origin'] == 'agent' else 'by the tool'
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
        name = r['reviewer'] + (f' ({r["reviewer_kind"]})' if 'reviewer_kind' in r else '')
        mark = 'b' if verdict != 'supported' else 'span'
        html.append(f'<div class="note">{reviewer_source(r["reviewer"], r.get("reviewer_kind"))} '
                    f'<{mark}>{e(verdict)} according to {e(name)}</{mark}> · {e(r["reason"])}</div>')
    return ''.join(html)


def _card(i, q, a, evidence, agent, others=()):
    """Everything said about one question, each part labelled with where it comes from."""
    anchor = f' id="{q["id"]}"' if q['group'] != 'custom' else ''
    html = [f'<article id="q-{i}"><div class="status"{anchor}><span class="c-{_topic(q)[1] or "accent"}">'
            f'{shell.icon(_topic(q)[0])}</span><small>QUESTION {i:02}</small>'
            f'<span class="badge">{_label(a, agent)}</span>']
    if any(_outside(a)):
        where = 'More to check' if _own(a) else 'More to check, in docs or tests only'
        html.append(f'<a class="badge warn" href="#checks-{i}">{where}</a>')
    html.append(f'</div><h3>{e(q["question"])}</h3>')
    for flag in a['flags']:
        if flag != 'Additional candidates outside cited lines' or not any(_outside(a)):
            html.append('<b>' + ('No AI scanner ran, so nothing was written about this question'
                                 if nobody(agent) and flag == 'Reader unsure' else e(FLAG.get(flag, flag))) + '</b> ')
    if a['status'] == 'not_found':
        html.append(f'<p class="by">{source(agent)}</p><p>The {noun(agent)} found nothing. That does not prove it is absent.</p>')
    if a['rejected_claims']:
        html.append(f'<p>Left out {_count(a["rejected_claims"], "statement")} whose quotes were not found in the code.</p>')
    rows = [(o, o['answers'][i-1]) for o in others]
    for n, (o, other) in enumerate(rows, 2):
        if other['status'] != a['status']:
            label = f'the second {noun(o["agent"])}' if n == 2 else f'{noun(o["agent"])} {n}'
            html.append(f'<p>{source(o["agent"])} <b>Scanners differ</b> · {label} answered '
                        f'{e(other["status"].replace("_", " "))}.</p>')
    for j, claim in enumerate(a['claims'], 1):
        refs = claim['citations']
        voices = 1 + sum(bool(other['overlaps'][j-1]) for _, other in rows)
        everyone_ai = is_ai(agent) and all(is_ai(o['agent']) for o, _ in rows)
        sites_here = claim.get('scanner_call_sites', 0)
        mix = _count(voices, 'AI scanner' if everyone_ai else 'author') + (' and a static scanner' if sites_here else '') + ' on these lines'
        html.append(f'<section id="claim-{i}-{j}"><div class="by">{source(agent)}<small>Statement {i}.{j}</small>'
                    f'<small>· {mix}</small></div><p>{e(claim["answer"])}</p>' + _meaning(claim))
        for n, (o, other) in enumerate(rows, 2):
            same = [other['claims'][k]['answer'] for k in other['overlaps'][j-1]]
            name = noun(o['agent'])
            title = f'Second {name} on the same lines' if n == 2 else f'{name[0].upper() + name[1:]} {n} on the same lines'
            if same:
                html.append(f'<div class="second"><div class="by">{source(o["agent"])}<small>{title}</small></div>'
                            + ''.join(f'<p>{e(text)}</p>' for text in same) + '</div>')
        if rows and voices == 1:
            html.append('<p class="note"><b>Only this AI scanner</b> quoted this code.</p>' if is_ai(agent) else
                        '<p class="note"><b>Only this person</b> quoted this code.</p>')
        if sites_here:
            more = f' · {sites_here - len(claim["scanner"])} more' if sites_here > len(claim['scanner']) else ''
            html.append(f'<div class="scanrow"><div class="by">{SCANNER}<small>{_count(sites_here, "call site")} found by a '
                        f'static scanner on the quoted lines. A call site is a line with a call, not an explanation{more}</small></div><ul>'
                        + ''.join(f'<li>{e(x["rule"])} · {_source(evidence.base, x["path"], x["line"])}</li>'
                                  for x in claim['scanner']) + '</ul></div>')
        html.append(evidence.branches(refs) + evidence.excerpts(i, j, refs) + '</section>')
    for n, (o, other) in enumerate(rows, 2):
        if other['only']:
            name = noun(o['agent'])
            title = f'Only the second {name}' if n == 2 else f'Only {name} {n}'
            html.append(f'<div class="second"><div class="by">{source(o["agent"])}<small>{title} · quotes confirmed, '
                        'shown as links</small></div>')
            for k in other['only']:
                claim = other['claims'][k]
                links = ', '.join(_source(evidence.base, r['path'], r['start'], r['end']) for r in claim['citations'])
                html.append(f'<p>{e(claim["answer"])}<br><span class="note">{links}</span></p>')
            html.append('</div>')
        if other['rejected_claims']:
            html.append(f'<p class="note">Left out {_count(other["rejected_claims"], "further statement")} '
                        'whose quotes were not found in the code.</p>')
    html.append(f'<p class="note">{source(agent)} <strong>What the {noun(agent)} did not check</strong> · {e(a["limits"])}</p>')
    html.append(_searches(i, q, a, evidence.base))
    html.append('<small><a href="#summary">Back to the summary</a> · '
                '<a href="#method">How to repeat this check</a></small></article>')
    return ''.join(html)


def _legend(report):
    """Say once, before any statement, which labels exist and how much each is worth."""
    agent = report['agent']
    claims = [c for a in report['answers'] for c in a['claims']]
    def setup(a):
        return f' Settings: {e(a["settings"])}.' if a.get('settings') else ''
    rows = [(source(agent), f'{_count(len(claims), "statement")}. '
             + ('No AI scanner and no person wrote statements for this review. The page lists call sites found by '
                'static scanners and word searches. Nothing here explains what the code does.' if nobody(agent) else
                'Written by an AI scanner, which is an AI model. It can be wrong, incomplete or overconfident.' if is_ai(agent)
                else 'Written by a person who named themselves. The name is not verified.') + setup(agent))]
    for o in _others(report):
        n = sum(len(x['claims']) for x in o['answers'])
        rows.append((source(o['agent']), f'{_count(n, "statement")} from a further reading of the same code, '
                     + ('also by an AI scanner.' if is_ai(o['agent']) else 'by a person who named themselves.')
                     + setup(o['agent'])))
    sites = sum(a['static_sites'] for a in report['answers'])
    ran, off = _scanners(report)
    detail = ''
    used = [r for r in ran if r['files'] or r['failed']]
    if used:
        detail += ' Static scanners that ran: ' + ', '.join(
            f'{e(r["name"])} ({_count(r["files"], "file")}' + (f', {r["failed"]} failed' if r['failed'] else '') + ')'
            for r in used) + '.'
    elif ran:
        detail += ' None of the static scanners that were on reads a file type found in this project.'
    if off:
        detail += ' Switched off for this review: ' + ', '.join(e(r['name']) for r in off) + '.'
    if _no_scanner(report):
        rows.append((SCANNER, 'No static scanner ran for this review, so there is no list of call sites. Word searches '
                     'still ran.' + detail))
    else:
        rows.append((SCANNER, f'{_count(sites, "call site")} found by static scanners, plus word searches. A static scanner is a '
                     'program with fixed rules and no AI. A call site says that a kind of call exists on a line. '
                     'It explains nothing.' + detail))
    rows.append((TOOL, 'The tool compared every quoted line with this exact version of the code. '
                 'That confirms the quote, not the statement.'))
    for r in report.get('reviewers', ()):
        rows.append((reviewer_source(r['reviewer'], r.get('kind')),
                     'Compared statements with the quoted code and recorded a verdict. '
                     + ('This reviewer is an AI model.' if r.get('kind') == 'model' else 'The name is self-reported.')))
    ai = is_ai(agent) or any(is_ai(o['agent']) for o in _others(report))
    lead = ('Every statement on this page was written by an AI scanner unless its label says otherwise.'
            if ai else 'No statement on this page is labelled as written by an AI scanner.')
    return (f'<div class="card legend" id="sources"><strong>Where each part of this page comes from</strong>'
            f'<p class="small mute">{lead} Nothing is merged: when two sources speak about the same lines, '
            'both are shown.</p><dl>' + ''.join(f'<dt>{label}</dt><dd>{text}</dd>' for label, text in rows)
            + '</dl></div>')


def _rely(report, evidence):
    """Three checks, weakest first, then how much of the code the statements draw on."""
    counts = report['counts']
    claims = [c for a in report['answers'] for c in a['claims']]
    total = counts['claims'] + counts['rejected_claims']
    checked = sum(c['meaning'] != 'unreviewed' for c in claims)
    quoted = 100 * counts['claims'] / total if total else 0
    seen = 100 * checked / len(claims) if claims else 0
    left = (f' {_count(counts["rejected_claims"], "statement")} left out because a quote was not found.'
            if counts['rejected_claims'] else '')
    if 'judgments' in report:
        verdicts = 'Reviewer verdicts · ' + ' · '.join(f'{n} {e(k)}' for k, n in sorted(report['judgments'].items()))
    else:
        verdicts = 'No reviewer has confirmed the statements yet.'
    cited = len({r['path'] for c in claims for r in c['citations']})
    share = 100 * cited / report['files'] if report['files'] else 0
    reading = 'a partial reading' if share < 50 else 'most files quoted'
    rows = [f'<aside>{_count(report["files"], "file")} searched · {len(report["skipped"])} could not be read</aside>',
            _people(report)]
    if report['analyzer'].get('parse_failures'):
        rows.append(f'<aside>{_count(report["analyzer"]["parse_failures"], "file")} a static scanner could not read</aside>')
    if counts['no_search_hits']:
        rows.append(f'<aside>{_count(counts["no_search_hits"], "question")} where searches found nothing. '
                    'That does not prove nothing is there.</aside>')
    if not report.get('comparison'):
        rows.append('<aside>Newer versions were not checked.</aside>')
    return ('<section class="sec rely" id="rely"><h2>How much to rely on this review</h2>'
            '<p class="help">Three checks, from weakest to strongest. Only the last one means someone confirmed '
            'the answers are right.</p><div class="grid g3">'
            f'<div class="card stat">{shell.tile("message-square-text", "vio")}<div><b>{counts["claims"]}</b>'
            '<strong>Statements written</strong><p>' + ('No AI scanner ran, so nobody wrote statements about this version.'
                                                        if nobody(report['agent']) else
                                                        'Short facts the ' + noun(report['agent']) + ' wrote about this version.')
            + '</p></div></div>'
            f'<div class="card stat">{shell.ring(quoted, "green", "Share of quotes confirmed")}<div>'
            f'<b class="c-ok">{counts["claims"]} of {total}</b><strong>Quotes confirmed</strong>'
            f'<p>Every quoted line of code exists in this exact version.{left}</p></div></div>'
            f'<div class="card stat">{shell.ring(seen, "ambermid", "Share checked by a reviewer")}<div>'
            f'<b class="c-{"ok" if checked else "warn"}">{checked} of {len(claims)}</b>'
            f'<strong>Checked by a reviewer</strong><p>{verdicts}</p></div></div></div>'
            '<div class="card cover"><div class="row"><strong>How much of the code was read</strong>'
            f'<span class="small mute">{cited:,} of {_count(report["files"], "file")} quoted · {reading}</span></div>'
            f'{shell.meter(share)}<div class="people">{"".join(rows)}</div></div>{_legend(report)}</section>')


def _coverage(report):
    """Which scanners ran, which were off, and how complete the review is, in numbers that can be opened."""
    agent = report['agent']
    answers = report['answers']
    claims = [c for a in answers for c in a['claims']]
    rows = [f'<tr><th scope="row">{source(agent)}</th><td>{shell.chip("On", "ok")}</td>'
            f'<td>{_count(len(claims), "statement")}'
            + (f'<br><span class="small mute">{e(agent["settings"])}</span>' if agent.get('settings') else '')
            + '</td></tr>']
    if nobody(agent):
        rows = [f'<tr><th scope="row"><span class="src ai">{shell.icon("bot", 14)}AI scanner</span></th>'
                f'<td>{shell.chip("Off", "warn")}</td><td>No AI scanner ran for this review. This page lists call sites '
                'in the code and has no statements about what they do.</td></tr>']
    for r in report.get('not_used', ()):
        rows.append(f'<tr><th scope="row"><span class="src ai">{shell.icon("bot", 14)}AI scanner · {e(r["name"])}</span></th>'
                    f'<td>{shell.chip("Not used", "warn")}</td><td>{e(r["reason"])}</td></tr>')
    for o in _others(report):
        n = sum(len(x['claims']) for x in o['answers'])
        rows.append(f'<tr><th scope="row">{source(o["agent"])}</th><td>{shell.chip("On", "ok")}</td>'
                    f'<td>{_count(n, "statement")}'
                    + (f'<br><span class="small mute">{e(o["agent"]["settings"])}</span>' if o['agent'].get('settings') else '')
                    + '</td></tr>')
    listed = report.get('scanners')
    if listed is None:
        rows.append(f'<tr><th scope="row">{SCANNER}</th><td>{shell.chip("Not recorded", "warn")}</td>'
                    '<td>This report does not say which static scanners ran.</td></tr>')
    for r in listed or ():
        label = f'<span class="src scan">{shell.icon("scan-search", 14)}Static scanner · {e(r["name"])}</span>'
        if not r['enabled']:
            rows.append(f'<tr><th scope="row">{label}</th><td>{shell.chip("Off", "warn")}</td>'
                        '<td>Switched off for this review. Its call sites are missing from this page.</td></tr>')
        elif not r['files'] and not r['failed']:
            rows.append(f'<tr><th scope="row">{label}</th><td>{shell.chip("On, nothing to read", "", "info")}</td>'
                        '<td>This project has no file of a type it reads.</td></tr>')
        else:
            failed = f', <b>{r["failed"]:,} failed</b>' if r['failed'] else ''
            rows.append(f'<tr><th scope="row">{label}</th><td>{shell.chip("On", "ok")}</td>'
                        f'<td>{_count(r["files"], "file")} read{failed} · {_count(r['call_sites'], "call site")} found</td></tr>')
    for r in report.get('reported', ()):
        same = sum(bool(s['static_rules_total']) for s in r['call_sites'])
        rows.append(f'<tr><th scope="row">{reporter_source(r)}</th><td>{shell.chip("Reported call sites", "", "list-checks")}</td>'
                    f'<td>{_count(len(r["call_sites"]), "call site")} reported · {same} also found by a static scanner'
                    + (f' · <b>{len(r["left_out"])} left out</b>' if r['left_out'] else '')
                    + ' · <a href="#reported">see them</a></td></tr>')
    for r in report.get('reported_not_used', ()):
        rows.append(f'<tr><th scope="row"><span class="src ai">{shell.icon("bot", 14)}AI scanner · {e(r["name"])}</span></th>'
                    f'<td>{shell.chip("Reported call sites not used", "warn")}</td><td>{e(r["reason"])}</td></tr>')
    rows.extend(runtime_page.rows(report.get('runtime')))
    stats = report['analyzer']
    scanned = sum(r['files'] for r in listed or ())
    failed = stats.get('parse_failures', 0)
    uncovered = stats.get('without_adapter', 0) + stats.get('scanner_off', 0)
    cited = len({r['path'] for c in claims for r in c['citations']})
    found_sites = sum(a['static_sites'] for a in answers)
    quoted = sum(c.get('scanner_call_sites', 0) for c in claims)
    open_own = sum(a.get('outside_own_sites', 0) for a in answers)
    checked = sum(c['meaning'] != 'unreviewed' for c in claims)
    left = report['counts']['rejected_claims']
    reported_n, reported_new, reported_left = qa_reported.totals(report.get('reported'))

    def row(label, value, note, warn=False):
        mark = ' class="c-warn"' if warn else ''
        return f'<tr><th scope="row">{label}</th><td class="num"><strong{mark}>{value:,}</strong></td><td class="small mute">{note}</td></tr>'
    table = ''.join((
        row('Files in this version', report['files'] + len(report['skipped']), 'Every file of the pinned version.'),
        row('Files that could not be read', len(report['skipped']),
            'Binary or not text. <a href="#method">Listed under How this was checked</a>.', bool(report['skipped'])),
        row('Files read by a static scanner', scanned, 'Files of a type an enabled static scanner reads.'),
        row('Files no static scanner covers', uncovered,
            'Other file types, or types whose static scanner was off. Only word searches and AI scanners saw them.',
            bool(uncovered)),
        row('Files a static scanner failed on', failed, 'Read errors are counted, never hidden.', bool(failed)),
        row('Files quoted in statements', cited, 'The statements rest on these files only.'),
        row('Call sites found by static scanners', found_sites, 'Counted per question.'),
        row('Call sites on quoted lines', quoted, 'A statement quotes the line the call site is on.'),
        row('Call sites in the project’s own code that no statement quotes', open_own,
            '<a href="#more">Listed under Where there is more to check</a>.', bool(open_own)),
        *((row('Call sites reported by an AI scanner or a person', reported_n,
               'Lines someone pointed at. The tool confirmed each line reads as quoted, not what it does. '
               '<a href="#reported">Listed separately</a>.'),
           row('Reported call sites no static scanner found', reported_new, 'What the fixed rules missed.'),
           row('Reported call sites left out', reported_left,
               'The line is not in this version or does not read as quoted.', bool(reported_left)))
          if 'reported' in report else ()),
        row('Statements shown', len(claims), 'Each with at least one confirmed quote.'),
        row('Statements left out', left, 'A quote was not found in this version, so the statement is not shown.', bool(left)),
        row('Statements checked by a reviewer', checked, 'A named reviewer recorded a verdict.', checked < len(claims)),
    ))
    return ('<section class="sec" id="coverage"><h2>What ran and how complete this is</h2>'
            '<p class="help">First, every scanner and whether it was on. Then the numbers behind this review. '
            'A publisher chooses the scanners. You can repeat the check with all of them on: '
            '<code>python3 -m portal qa audit report.json --git CLONE</code>.</p>'
            '<div class="card scroll"><table class="tbl stack"><thead><tr><th scope="col">Scanner</th>'
            '<th scope="col">State</th><th scope="col">What it did</th></tr></thead><tbody>' + ''.join(rows)
            + '</tbody></table></div><div class="card scroll" style="margin-top:16px"><table class="tbl">'
            '<thead><tr><th scope="col">Measure</th><th scope="col" class="num">Count</th><th scope="col">Meaning</th>'
            '</tr></thead><tbody>' + table + '</tbody></table></div>' + _tool(report) + '</section>')


def _tool(report):
    """Which copy of the tool made this page. It repeats the publisher's statement and verifies nothing."""
    stated = report.get('tool')
    label = tool.describe(stated)
    if stated is None or not tool.valid(stated):
        chip = shell.chip('Not recorded', 'warn')
        detail = 'This report does not say which version of the tool made it.'
    else:
        if stated['release'] is not None:
            chip = shell.chip('Official release', '', 'badge-check')
        elif stated['commit'] is not None:
            chip = shell.chip('Unreleased version', '', 'info')
        else:
            chip = shell.chip('Changed or unreleased copy', 'warn')
        detail = (f'Software Evidence, {e(label)}. Fingerprint of the tool’s files: '
                  f'<code>{e(stated["sha256"])}</code>.')
    return ('<div class="card" id="tool" style="margin-top:16px;padding:14px 18px"><h3>The tool that made this page</h3>'
            f'<p>{chip} {detail}</p>'
            '<p class="small mute">The publisher’s copy of the tool reported this about itself. A changed copy '
            'could report anything, so do not rely on this line alone. The check above, run from your own copy '
            'of the tool, compares it with the official versions and repeats the review.</p></div>')


def _table(report):
    """One row per question: the first statement and what is left to check."""
    rows = []
    for i, (q, a) in enumerate(zip(report['request']['questions'], report['answers'], strict=True), 1):
        mark, tone = _topic(q)
        if a['claims']:
            more = len(a['claims']) - 1
            short = e(a['claims'][0]['answer']) + (
                f' <a class="small" href="#q-{i}">+{more} more</a>' if more else '')
        elif a['status'] == 'not_found':
            short = f'<span class="mute">The {noun(report["agent"])} found nothing. That does not prove it is absent.</span>'
        else:
            short = '<span class="mute">' + e(_label(a, report['agent'])) + '</span>'
        if a.get('outside_own_sites'):
            left = shell.chip(_count(a['outside_own_sites'], 'more call site'), 'warn', href=f'#checks-{i}')
        elif _own(a):
            left = shell.chip('Related text not quoted', 'warn', href=f'#checks-{i}')
        elif any(_outside(a)):
            left = shell.chip('In docs or tests only', '', 'info', href=f'#checks-{i}')
        elif _no_scanner(report):
            left = shell.chip('No static scanner ran', '', 'info')
        else:
            left = shell.chip('Nothing further found', '', 'circle-check')
        rows.append(f'<tr><th scope="row"><a class="row nw" href="#q-{i}">'
                    f'<span class="c-{tone or "accent"}">{shell.icon(mark)}</span>{e(_name(q))}</a></th>'
                    f'<td>{short}</td><td data-l="Still to check">{left}</td></tr>')
    return ('<section class="sec" id="summary"><h2>Summary by question</h2>'
            '<p class="help">' + ('No AI scanner ran, so there are no short answers. '
                                  if nobody(report['agent']) else
                                  f'The short answer to each question is the first statement of {source(report["agent"])}. ')
            + 
            'The last column comes from the static scanners. Open a question to read every statement and '
            'the code behind it.</p><div class="card"><table class="tbl stack"><thead><tr><th scope="col">Question</th>'
            f'<th scope="col">Short answer · {"none, no AI scanner ran" if nobody(report["agent"]) else "AI-written" if is_ai(report["agent"]) else "written by a person"}</th>'
            '<th scope="col">Still to check · static scanner</th></tr></thead><tbody>'
            + ''.join(rows) + '</tbody></table></div></section>')


def _more(report):
    answers, questions = report['answers'], report['request']['questions']
    extra = [i for i, a in enumerate(answers, 1) if any(_outside(a))]
    sites = sum(a['outside_sites'] for a in answers)
    patterns = sum(_outside(a)[0] for a in answers)
    pending = [i for i, a in enumerate(answers, 1)
               if a['result'] in ('rejected', 'coverage_gap')
               or any(flag != 'Additional candidates outside cited lines' for flag in a['flags'])
               or any(c['meaning'] in ('incorrect', 'inconclusive') for c in a['claims'])]

    def links(numbers):
        return '<div class="jump">' + ''.join(
            f'<a class="warn" href="#q-{i}">{i:02} · {e(_name(questions[i-1]))}</a>' for i in numbers) + '</div>'
    html = ['<section class="sec" id="more"><h2>Where there is more to check</h2>']
    if extra:
        own = [i for i in extra if _own(answers[i-1])]
        rest = [i for i in extra if i not in own]
        html.append('<p class="help">The tool’s own searches found related code that the statements do not quote: '
                    f'{_count(patterns, "search")} and {_count(sites, "call site")} in the code. '
                    f'That covers {_count(len(extra), "question")} with more to check. A longer bar means more '
                    'unread code. It is not a risk score.</p>')
        ranked = sorted((i for i in own if answers[i-1].get('outside_own_sites')),
                        key=lambda i: -answers[i-1]['outside_own_sites'])
        if ranked:
            top = answers[ranked[0]-1]['outside_own_sites']
            html.append('<div class="card bars">')
            for i in ranked:
                mark, tone = _topic(questions[i-1])
                n = answers[i-1]['outside_own_sites']
                html.append(f'<a class="r" href="#checks-{i}"><span><i class="c-{tone or "accent"}">{shell.icon(mark)}</i>'
                            f'{e(_name(questions[i-1]))}</span>{shell.meter(100 * n / top, tone)}'
                            f'<small>{_count(n, "call site")}</small></a>')
            html.append('</div>')
        words = [i for i in own if i not in ranked]
        if words:
            html.append('<p class="note">Related words found in the project’s own files, not quoted</p>' + links(words))
        if rest:
            html.append('<p class="note">Only in documentation, tests or bundled files</p>' + links(rest))
    else:
        html.append('<p class="help">' + (
            'No static scanner ran for this review, so this page cannot list further call sites. Word searches found '
            'nothing beyond the quotes.' if _no_scanner(report) else
            'Nothing more to check. The tool’s own searches found no related code beyond the quotes.') + '</p>')
    if pending:
        html.append('<h3 style="margin-top:18px">Answers that need attention</h3>' + links(pending))
    html.append('<p class="note">A confirmed quote shows that the code exists. It does not show when that code '
                'runs, or that nothing else does the same job.</p></section>')
    return ''.join(html)


def _head(report, base, home):
    req, counts = report['request'], report['counts']
    commit, agent = req['commit'], report['agent']
    tag = req['tag'] or 'Commit only'
    root = home[:-len('index.html')] + '../' if home else None
    acts = [f'<a class="btn" rel="noreferrer" href="{base}/tree/{commit}">{shell.icon("code")}Source code</a>']
    if root:
        acts.append(f'<a class="btn ai" href="{e(root)}{shell.AGENTS_PAGE}">{shell.icon("bot")}Ask your AI agent</a>')
    acts += [f'<a class="btn" href="brief.json">{shell.icon("file-text")}Short data for AI agents</a>',
             f'<a class="btn primary" href="report.json">{shell.icon("download")}Full data</a>']
    html = []
    if home:
        html.append(f'<p class="crumb"><a href="{e(home)}">All source reviews</a> / {e(req["repo"])} / {e(tag)}</p>')
    html.append(f'<header class="card head" id="overview"><div class="row nw">{shell.tile("package")}<div>'
                f'<h1>{e(req["repo"])} <span class="chip">{e(tag)}</span></h1>'
                f'<p class="small mute">Code review of one version · {"" if nobody(agent) else "read by "}{source(agent)} · '
                f'<a rel="noreferrer" href="{base}/tree/{commit}">{e(tag)} · {commit}</a></p></div></div>'
                f'<div class="row acts">{"".join(acts)}</div>')
    comparison = report.get('comparison')
    if comparison and comparison['commit'] != commit:
        html.append(f'<div class="alert"><strong>A newer version exists: {e(comparison["tag"])}. This page describes '
                    f'{e(req["tag"] or "an older commit")}.</strong>'
                    '<details><summary>For maintainers · review the newer version</summary>'
                    '<pre>python3 -m portal qa export ' + e(req['repo']) + ' --git CLONE --tag '
                    + e(comparison['tag']) + ' --out next-request.json</pre></details></div>')
    if counts['rejected']:
        html.append(f'<em>{_count(counts["rejected"], "answer")} with a quote that was not found in the code</em>')
    html.append('</header>')
    return ''.join(html), root


def _toc(report):
    rows = ['<nav class="card toc" aria-label="On this page"><h2>On this page</h2>'
            '<a href="#rely">How much to rely on it</a><a href="#sources">Where each part comes from</a>'
            '<a href="#coverage">What ran and how complete</a>'
            + ('<a href="#reported">Reported call sites</a>' if report.get('reported') else '')
            + ('<a href="#runtime">What it did when it was run</a>' if report.get('runtime') else '') +
            '<a href="#summary">Summary by question</a>'
            '<a href="#more">Where there is more to check</a><a href="#questions">Answers in detail</a>'
            '<a href="#method">How this was checked</a><h2>Questions</h2>']
    for i, (q, a) in enumerate(zip(report['request']['questions'], report['answers'], strict=True), 1):
        rows.append(f'<a href="#q-{i}">{shell.icon(_topic(q)[0], 16)}{e(_name(q))}<span class="n">{len(a["claims"])}</span></a>')
    return ''.join(rows) + '</nav>'


def _glance(report):
    """Every statement in one place. Every line links to its evidence below."""
    req, others = report['request'], _others(report)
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
                if others and not any(o['answers'][i-1]['overlaps'][j-1] for o in others):
                    mark += ' <span class="solo">one AI scanner only</span>'
                rows.append(f'<li>{e(c["answer"])} <a href="#claim-{i}-{j}">{i}.{j}</a>{mark}</li>')
            extra = ''
            only = sum(len(o['answers'][i-1]['only']) for o in others)
            if only:
                extra = (f'<li class="note">{_count(only, "more statement")} '
                         + ('from the second AI scanner only</li>' if len(others) == 1 else 'from other AI scanners only</li>'))
            if a['outside_sites']:
                # A reading of a large tree is a sample. Say how much the tool saw beyond it.
                extra += (f'<li class="note">Partial · the tool found {_count(a["outside_sites"], "more call site")} '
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
            open_.append(label + ' · ' + e(_label(a, report['agent']).lower()))
    reviewed = any(c['meaning'] != 'unreviewed' for a in report['answers'] for c in a['claims'])
    state = ('Statements marked “checked” were compared with the quoted code by a named reviewer.'
             if reviewed else 'No reviewer has checked yet whether the statements are right.')
    cited = len({r['path'] for a in report['answers'] for c in a['claims'] for r in c['citations']})
    html = ['<details class="card glance" id="glance"><summary>Every statement in one list</summary>',
            f'<p class="note">{source(report["agent"])} read this version of the code and wrote the statements below. A tool then '
            f'confirmed that every line of code it quotes really exists in this version. {state} '
            f'The statements draw on {cited} of {_count(report["files"], "file")}.</p>']
    if nobody(report['agent']):
        html[1] = ('<p class="note">No AI scanner ran for this review, so there are no statements. The sections above '
                   'list the call sites static scanners found.</p>')
    html.extend(found)
    if nothing:
        html.append('<h3>Searched, nothing found</h3><p>' + ' · '.join(nothing) +
                    '</p><p class="note">This does not prove it is absent.</p>')
    if open_:
        html.append('<h3>Not determined</h3><p>' + ' · '.join(open_) + '</p>')
    html.append('</details>')
    return ''.join(html)


def _people(report):
    rows = []
    for n, second in enumerate(_others(report), 2):
        c = second['counts']
        rows.append(f'{"Second" if n == 2 else f"Number {n}"} · {source(second["agent"])} · '
                    f'{_count(c["shared_lines"], "statement")} on code both quoted · '
                    f'{c["only_first"]} only the first · {c["only_second"]} only the second · '
                    f'{_count(c["status_differs"], "question")} answered differently')
    for r in report.get('reviewers', ()):
        rows.append(f'Reviewer · {e(r["reviewer"])}' + (f' ({e(r["kind"])})' if 'kind' in r else '')
                    + ' ' + reviewer_source(r['reviewer'], r.get('kind')))
    return ''.join(f'<aside>{row}</aside>' for row in rows)


def render(report, context=None, home=None):
    """``home`` is the address of the list of reviews when the page is part of the published site."""
    req = report['request']
    base = 'https://github.com/' + req['repo']
    commit = req['commit']
    agent = report['agent']
    evidence = Evidence(report['answers'], base + '/blob/' + commit + '/', context or {})
    head, root = _head(report, base, home)
    html = [head, _rely(report, evidence), _coverage(report), _reported(report, base + '/blob/' + commit + '/'), runtime_page.section(report.get('runtime')), '<div class="cols">', _toc(report), '<div>', _table(report),
            _more(report), _glance(report),
            '<section class="sec" id="questions"><h2>Answers in detail</h2><p class="help">One card per question. '
            'Each statement shows its labels and the code it rests on.</p>']
    group = None
    for i, (q, a) in enumerate(zip(req['questions'], report['answers'], strict=True), 1):
        if group != q['group']:
            group = q['group']
            html.append('<h3 class="eyebrow mute" style="margin-top:18px">' + {
                'trust': 'Trust questions', 'behavior': 'Features and tests',
                'custom': 'Reviewer questions'}[group] + '</h3>')
        html.append(_card(i, q, a, evidence, agent, _others(report)))
    html.extend(['</section><section class="sec method" id="method"><h2>How this was checked</h2>',
                 '<p class="help">What the tool did, what it cannot see and how to repeat the check yourself.</p>',
                 f'<p>{source(agent)} · Question list v1</p>',
                 f'<p>{evidence.total} citations · {evidence.total-len(evidence.refs)} repeated uses. '
                 'Exact lines were compared with Git blobs. Identical ranges share one excerpt. '
                 'Case-insensitive literal searches cover readable UTF-8 files, including tests, '
                 'documentation and bundled code. Counts of patterns and calls are per question.</p>',
                 '<p>Branch links mark syntax near cited lines. A statement after a conditional '
                 'may never execute. Open its source to check the control flow. '
                 'Conditions can be missing, especially in unsupported files. '
                 'This is not a vulnerability assessment.</p>',
                 '<p>Static scanner file and call site counts · ',
                 e(str(report['analyzer'])), '</p><details><summary>Skipped files</summary><ul>'])
    html.extend(f'<li>{e(x["path"])} · {e(x["reason"])}</li>' for x in report['skipped'])
    html.extend(['</ul></details><p>Use the original request, response and pinned clone.</p>',
                 '<pre>python3 -m portal qa check response.json --request request.json --git CLONE</pre>',
                 f'<small class="mute">Request SHA-256 · {req["request_sha256"]}</small></section></div></div>'])
    return shell.page('Source review · ' + req['repo'], ''.join(html), home=root, active='reviews',
                      css=REVIEW_STYLE)
