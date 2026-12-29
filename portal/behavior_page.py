"""Static, offline-readable results for the portable Python behavior tests."""
from collections import Counter
from html import escape as e
from pathlib import Path
import re
from urllib.parse import quote

from .behavior_agent import CONTRACT as PAIRED
from .core import DIGEST, OID, encode, require, sha
from .projects import REPO, pin

LABELS = {'pass':'Passed', 'fail':'Failed', 'error':'Run error'}
CSS = """
body{overflow-wrap:anywhere}main,nav{max-width:1060px}
nav{flex-wrap:wrap;padding-block:1rem}h1{margin-top:2rem}
.intro{max-width:85ch;color:#395347;margin:1rem 0}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:.75rem;margin:1.5rem 0 .8rem}
.stats div{border:1px solid var(--line);border-radius:.65rem;padding:.8rem 1rem;color:var(--dim)}
.stats b{font-size:1.9rem;letter-spacing:-.04em;font-variant-numeric:tabular-nums;display:block;color:var(--ink)}
.stats .bad b{color:#973a1b}.stats .good b{color:var(--green)}
.detail{margin-top:1rem}.detail dt{font-weight:600}.detail dd{margin:0 0 .65rem}
.jump{margin:1.5rem 0 2.25rem;display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(min(265px,100%),1fr))}
.jump a{display:grid;gap:.35rem;padding:.75rem 1rem;border-radius:8px;background:var(--pale)}
.jump a:hover{background:#e7f5ed}.jump a small{font-weight:400;color:var(--dim)}
section,.cases tr{scroll-margin-top:.9rem}.source{margin:5px 0 12px}
section p{margin:.55rem 0}.limit{color:var(--dim);font-size:.93rem}
table{width:100%;border-spacing:0;text-align:left;font-size:.94rem;table-layout:fixed}
caption{text-align:left;font-weight:600;padding:1.1rem 0 .55rem}
th,td{padding:.7rem;border-bottom:1px solid var(--line);vertical-align:top}
thead th{font-size:.86rem;background:var(--pale)}thead th:last-child{width:8rem}
tbody th{font-weight:500}.cases a{font:12px ui-monospace,monospace}.cases .kind{display:block;margin-bottom:.25rem}
.control{display:inline-block;font-size:.77rem;background:#e6eef7;color:#224766;padding:1px .45rem;border-radius:4px;margin-left:.45rem}
.outcome{display:inline-block;font-weight:600}.error{background:#fff3db;color:#855412}
.cases tr:target{background:#fdf7dd}.caution{color:#973a1b;font-weight:600}.top{font-size:.9rem}
@media(max-width:650px){
.stats{grid-template-columns:1fr 1fr}.stats div{padding:.5rem .75rem}
table,caption,tbody,tr,td,th{display:block}thead{position:absolute;clip-path:inset(100%);width:1px;height:1px;overflow:hidden}
th,td{border:none;padding:.25rem 0}.cases tr{border-bottom:1px solid var(--line);padding:.7rem 0}
td[data-label]::before{content:attr(data-label) " · ";font-weight:600}
}
"""


def _path(path):
    require(isinstance(path,str) and path.isprintable() and '\\' not in path and
            all(p not in ('','.','..') for p in path.split('/')), 'Invalid path')
    return quote(path, safe='/')


def _digest(value):
    require(isinstance(value,str) and re.fullmatch(DIGEST,value), 'Invalid checksum')
    return value


def _provenance(report, key, proposed):
    origin = report['origin']
    if origin is None:
        tool = None
        note = 'Local run. This report has no GitHub replay record.'
        checkout = 'Use the trusted copy of the evidence generator that produced this report.'
    else:
        repo, revision, run, attempt = (origin[k] for k in ('repo','revision','run','attempt'))
        require(re.fullmatch(REPO,repo) and repo.split('/')[1] not in ('.','..') and
                re.fullmatch(OID,revision) and type(run) is type(attempt) is int
                and min(run,attempt)>0, 'Invalid workflow origin')
        root = 'https://github.com/'+repo
        tool = f'{root}/blob/{revision}'
        note = (f'<a href="{root}/actions/runs/{run}/attempts/{attempt}">GitHub run {run} · attempt {attempt}</a>'
                ' · Two jobs ran the cases in opposite orders. Each case counts once.')
        checkout = f'Use a trusted checkout of the <a href="{root}/tree/{revision}">evidence generator at {revision}</a>.'
    explanation = ''
    if proposed:
        fixed = report['counts']['cases'] - proposed
        fixed_label = '1 case' if fixed == 1 else f'{fixed} cases'
        guide = f' <a href="{tool}/BEHAVIOR.md">Read the test guide</a>.' if tool else ''
        explanation = f"""<div class="detail"><p><strong>{proposed} cases from adopted agent proposals · {fixed_label} from fixed templates</strong></p>
<p>Agent proposals supply synthetic inputs and predictions. A fixed runner compares each prediction with the function’s return value.
Even a matching prediction can describe unintended behavior. The report does not verify the identity of the model or reviewer.{guide}</p></div>"""
    bindings = []
    for path,digest in sorted(report['programs'].items()):
        url = _path(path)
        label = f'<a href="{tool}/{url}">{e(path)}</a>' if tool else e(path)
        bindings.append(f'<dt>{label}</dt><dd><code>{_digest(digest)}</code></dd>')
    return f"""{explanation}<p class="sub">{note}</p>
<details class="scope" id="verify"><summary>Reproduce the tests and check the hashes</summary>
<div class="detail"><p>{checkout} Review the test code before running it. Use Python 3.12 and Docker on a disposable x86_64 Linux machine.
Save <a href="behavior.json" download>behavior.json</a> in the generator root and put a local clone with the release tag and commit in <code>../{key}</code>.</p>
<code class="recipe">python3 -m portal behavior verify --project {key} --git ../{key} --report behavior.json</code>
<p>The container image may need to download before the tests can run.</p>
<dl><dt>Container image</dt><dd><code>{e(report['image'])}</code></dd>
<dt>Plan SHA-256</dt><dd><code>{_digest(report['plan_sha256'])}</code></dd></dl>
<h3>Program hashes · SHA-256</h3><dl>{''.join(bindings)}</dl></div></details>"""


def _proposal(group):
    proposal = group.get('proposal')
    require(isinstance(proposal,dict) and isinstance(proposal.get('pairs'),list)
            and 2*len(proposal['pairs'])==len(group['cases'])
            and all(c['control'] is bool(index%2) for index,c in enumerate(group['cases'])),
            'Expected paired examples with a control for each prediction')
    request = _digest(proposal.get('request_sha256'))
    reply = _digest(proposal.get('reply_sha256'))
    base = 'behavior-'+request
    target = e(group['function']+' in '+group['path'])
    links = (f' <a href="{base}.request.json" aria-label="Agent request JSON for {target}">Agent request JSON</a>'
             f' <a href="{base}.reply.json" aria-label="Agent reply JSON for {target}">Agent reply JSON</a>')
    hashes = (f'<dt>Agent request SHA-256</dt><dd><code>{request}</code></dd>'
              f'<dt>Agent reply SHA-256</dt><dd><code>{reply}</code></dd>')
    return links, hashes


def _section(group, root, show_origins, answers):
    path, function, contract = (group[k] for k in ('path','function','contract'))
    anchor = 'fn-'+sha(encode([path,function,contract]))[:20]
    start, end = group['line'],group['end']
    require(type(start) is type(end) is int and 1<=start<=end and re.fullmatch(OID,group['blob']),
            'Invalid source reference')
    lines = f'L{start}-L{end}'
    source = f'{root}/{_path(path)}#{lines}'
    cases = group['cases']
    require(cases and len({c['id'] for c in cases})==len(cases), 'Expected unique cases per function')
    paired = contract == PAIRED
    require(paired == ('proposal' in group), 'Unexpected test origin')
    links, hashes = _proposal(group) if paired else ('','')
    kind = 'Adopted agent proposal' if paired else 'Fixed template'
    origin = f'<span>{kind}</span>' if show_origins else ''

    def value(text):
        return f'<code>{e(text)}</code>' if paired else e(text)

    rows = []
    for c in cases:
        outcome = c['outcome']
        require(outcome in LABELS and type(c['control']) is bool, 'Invalid test result')
        ident = anchor+'-'+sha(encode(c['id']))[:16]
        label = '<span class="control">Control</span>' if c['control'] else ''
        rows.append(f"""<tr id="{ident}"><th scope="row"><span class="kind"><a href="#{ident}">{e(c['id'])}</a>{label}</span>
{value(c['input'])}</th><td data-label="Expected">{value(c['expected'])}</td>
<td><span class="outcome {outcome}">{LABELS[outcome]}</span></td></tr>""")
    passed = sum(c['outcome']=='pass' for c in cases)
    summary = f'{passed} of {len(cases)} passed'
    warning = ''
    if any(c['control'] and c['outcome']!='pass' for c in cases):
        warning = '<p class="caution">A control did not pass. Review the comparison before drawing conclusions about this function.</p>'
    if anchor in answers:
        record=answers[anchor]
        ident=_digest(record['id'])
        links+=f' <a href="answer-{ident}.html">Read and reproduce the answer →</a>'
    name = e(function)
    jump = f'<a href="#{anchor}"><code>{name}</code><small>{e(path)}</small>{origin}<small>{summary}</small></a>'
    dependencies = ', '.join(map(e,group['dependencies'])) or 'None listed'
    return jump, f"""<section id="{anchor}">
<div class="row"><h2>{e(group['title'])}</h2><strong>{summary}</strong></div>
<div class="source"><a href="{source}">{e(path)} · {lines}</a><code>{name}</code>{origin}{links}</div>
<p>{e(group['method'])}</p><p class="limit"><b>Limits</b> · {e(group['limit'])}</p>
<details class="scope"><summary>Source and test details</summary><div class="detail"><dl>
<dt>Test template</dt><dd><code>{e(contract)}</code></dd>{hashes}<dt>Dependencies</dt><dd><code>{dependencies}</code></dd>
<dt>Git blob</dt><dd><code>{group['blob']}</code></dd>
<dt>File SHA-256</dt><dd><code>{_digest(group['sha256'])}</code></dd>
<dt>Source lines SHA-256</dt><dd><code>{_digest(group['span_sha256'])}</code></dd></dl></div></details>
{warning}<table class="cases"><caption>Generated cases for <code>{name}</code></caption>
<thead><tr><th scope="col">Synthetic input</th><th scope="col">Expected behavior</th><th scope="col">Result</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p><a class="top" href="#top">Back to overview ↑</a></p></section>"""


def render(report, answers=()):
    """Render only the fixed public fields of a verified report."""
    require(report['schema']=='software-evidence/behavior/1', 'Unexpected behavior schema')
    project = pin(report['project'])
    groups = report['results']
    require(groups and len({(g['path'],g['function'],g['contract']) for g in groups})==len(groups),
            'Expected distinct test groups')
    cases = [c for g in groups for c in g['cases']]
    observed = Counter(c['outcome'] for c in cases)
    counts = dict(functions=len(groups),cases=len(cases),controls=sum(c['control'] for c in cases),
                  **{k:observed[k] for k in LABELS})
    require(encode(counts)==encode(report['counts']), 'Test count mismatch')
    repo, commit = 'https://github.com/'+project['repo'],project['commit']
    proposed = sum(len(g['cases']) for g in groups if g['contract']==PAIRED)
    by_anchor={a['behavior_anchor']:a for a in answers}
    require(len(by_anchor)==len(answers) and all(a['project']==project for a in answers),
            'Wrong answer reference')
    content = [_section(g,f'{repo}/blob/{commit}',bool(proposed),by_anchor) for g in groups]
    status = {'pass':'good','fail':'bad','error':'bad'}
    metrics = ''.join(f'<div class="{status.get(key,"") if counts[key] else ""}"><b>{counts[key]}</b>{label}</div>'
                      for key,label in [('cases','Generated cases'),*LABELS.items()])
    name = e(project['name'])
    functions = 'one selected Python function' if len(groups)==1 else f'{len(groups)} selected Python functions'
    controls = 'one control case' if counts['controls']==1 else f"{counts['controls']} control cases"
    css = Path(__file__).with_name('explorer.css').read_text(encoding='utf-8')+CSS
    if proposed:
        css += '.cases tbody code{white-space:pre-wrap}.jump a span{font-size:.9rem}'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{name} · Generated behavior tests</title><style>{css}</style></head>
<body id="top"><header><nav><a class="home" href="index.html">← {name} source report</a>
<a href="#verify">Verify this report</a><a class="download" href="behavior.json" download>Download JSON ↓</a></nav></header>
<main><h1>{name} · Behavior tests</h1>
<div class="revision"><strong>{e(project['tag'])}</strong><a href="{repo}/tree/{commit}">{commit}</a></div>
<p class="intro">The runner exercised {functions} from this release with synthetic inputs.
It loaded each function with approved dependencies in a disposable Linux container. The full application, interface and live network stayed outside these tests.</p>
<div class="stats">{metrics}</div>
<p class="sub">The total includes {controls}. Controls change the input to check that the test distinguishes different outcomes.
A pass covers only the stated expectation. A failure means the expectation was unmet. A run error leaves the outcome unknown.</p>
{_provenance(report,project['id'],proposed)}
<div class="jump">{''.join(link for link,_ in content)}</div>
{''.join(section for _,section in content)}
<footer><a href="index.html">Source report</a> · <a href="behavior.json">Machine-readable results</a></footer></main></body></html>""".encode()
