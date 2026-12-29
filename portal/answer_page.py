"""One offline-readable answer, its contrasting cases and exact replay instructions."""
from html import escape as e
from pathlib import Path
import re

from .behavior_page import LABELS, _digest, _path
from .core import OID, encode, require, sha
from .projects import _repo, pin


CSS = """
body{overflow-wrap:anywhere}nav,main{max-width:946px}nav{flex-wrap:wrap;padding-block:14px}
main a{text-decoration:underline;text-underline-offset:3px}
main a:hover{text-decoration-thickness:2px}
a:focus-visible,summary:focus-visible{outline-color:var(--green)}
.revision{margin:32px 0 12px}.revision strong{color:var(--green)}
h1{max-width:38ch;letter-spacing:-.035em;text-wrap:balance}
.verdict{margin:20px 0;padding:14px 18px;border-left:4px solid var(--green);background:var(--pale)}
.verdict strong{color:var(--green);font-size:.9rem}.verdict p{font-size:1.18rem;margin-top:4px}
.warning{background:#fff5e2;border-color:#92410b}.warning strong,.warning b{color:#833605}
.boundary{margin-bottom:25px;max-width:78ch;color:#40574d}
.case-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:16px 0}
article{border:1px solid var(--line);border-radius:10px;padding:16px;display:flex;flex-direction:column}
.badge{font-size:.86rem;color:var(--green);padding:3px 9px;border-radius:5px;background:#e3f4eb}
.badge.warning{color:#833605;background:#fff0d8}
dt{font-size:.88rem;font-weight:600;color:var(--dim)}
dd{margin:4px 0 10px}article dl{flex:1}article code{white-space:pre-wrap;font-size:.95rem}
article a{font-size:.9rem;align-self:flex-start}section p{margin:.55rem 0}
ol{padding-left:1.35rem}li{margin:.65rem 0;max-width:83ch}
.recipe{font-size:.9rem;background:var(--pale)}footer code{display:block;margin-top:5px}
@media(max-width:650px){.case-grid{grid-template-columns:1fr}.revision{margin-top:20px}}
"""


def _case(case, anchor):
    label = 'Control' if case['control'] else 'Example'
    outcome = case['outcome']
    suffix = sha(encode(case['id']))[:16]
    warning = '' if outcome=='pass' else ' warning'
    return f"""<article>
<div class="row"><h3>{label}</h3><strong class="badge{warning}">{LABELS[outcome]}</strong></div>
<dl><dt>Synthetic input</dt><dd><code>{e(case['input'])}</code></dd>
<dt>Expected return value</dt><dd><code>{e(case['expected'])}</code></dd></dl>
<a href="behavior.html#{anchor}-{suffix}">View {label.lower()} in the test report →</a></article>"""


def _provenance(generator, origin):
    repo,rev = generator['repo'],generator['revision']
    if origin is None:
        require(repo is None and rev is None,'Unexpected local generator reference')
        return ('Local run. No hosted run is attached.',
                'Use a trusted copy of the original generator with the SHA-256 shown below. '
                'For custom locations, append <code>--registry DIR --plans DIR</code> to the command.')
    _repo(repo)
    run,attempt = origin['run'],origin['attempt']
    require(isinstance(rev,str) and re.fullmatch(OID,rev)
            and (repo,rev)==(origin['repo'],origin['revision'])
            and all(type(n) is int and n>0 for n in (run,attempt)), 'Invalid generator or workflow run')
    root = 'https://github.com/'+repo
    return (f'<a href="{root}/actions/runs/{run}/attempts/{attempt}">GitHub run {run} · attempt {attempt}</a>',
            f'Use a trusted checkout of <a href="{root}/tree/{rev}">{repo}</a> '
            f'at exactly <code>{rev}</code>.')


def render(record):
    """Render a validated portable record. Derive all links from pinned identities."""
    ident = _digest(record['id'])
    project = pin(record['project'])
    source = record['source']
    start,end = source['line'],source['end']
    require(type(start) is type(end) is int and 0<start<=end and re.fullmatch(OID,source['blob']),
            'Invalid source span')
    root = 'https://github.com/'+project['repo']
    commit = project['commit']
    lines = f'L{start}-L{end}'
    url = f"{root}/blob/{commit}/{_path(source['path'])}#{lines}"
    require(url==source['url'],'Source link differs from the pinned revision')
    anchor = record['behavior_anchor']
    cases = record['cases']
    require(re.fullmatch(r'fn-[0-9a-f]{20}',anchor) and len(cases)==2 and
            cases[0]['control'] is False and cases[1]['control'] is True and
            cases[0]['id']!=cases[1]['id'], 'Expected a test and a contrasting control')
    outcomes = {c['outcome'] for c in cases}
    status = 'error' if 'error' in outcomes else 'failed' if 'fail' in outcomes else 'supported'
    require(outcomes<=LABELS.keys() and record['status']==status, 'Inconsistent case outcomes')
    title = {'supported':'Supported by this pair','failed':'Expectation failed',
             'error':'Run error · answer unconfirmed'}[status]
    warning = '' if status=='supported' else ' warning'
    generator = record['generator']
    run,checkout = _provenance(generator,record['origin'])
    name,tag = e(project['name']),e(project['tag'])
    question = e(record['question'])
    download = f'answer-{ident}.json'
    css = Path(__file__).with_name('explorer.css').read_text(encoding='utf-8')+CSS
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{question} · {name} {tag}</title><style>{css}</style></head>
<body><header><nav><a class="home" href="index.html">← {name} source report</a>
<a href="#verify">Verify this answer</a><a class="download" href="{download}" download>Download answer JSON ↓</a></nav></header>
<main><div class="revision"><strong>{name} {tag}</strong> · <a href="{root}/tree/{commit}">{commit}</a></div>
<h1>{question}</h1>
<div class="verdict{warning}"><strong>{title}</strong><p>{e(record['answer'])}</p></div>
<p class="boundary"><b>Limits</b> · {e(record['limit'])}</p>
<section><h2>What the runner checked</h2>
<p>It called <code>{e(source['function'])}</code> in isolation. Read the exact source in
<a href="{url}"><code>{e(source['path'])} · {lines}</code></a>.</p>
<div class="case-grid">{''.join(_case(c,anchor) for c in cases)}</div>
<p>The control changes the input and predicts a different result. A pass means the return value and type
matched the prediction. A failure means they differed. A run error leaves the result unknown.</p>
<p class="sub"><a href="behavior.html#{anchor}">All cases for this function</a> · {run}</p></section>
<section id="verify"><h2>Verify this answer</h2>
<ol><li>{checkout} Inspect the test plan and runner before executing them.</li>
<li>Use Git, Python 3.12 and Docker on a disposable x86-64 Linux machine. Put a trusted clone of
<a href="{root}/tree/{commit}">{project['repo']}</a> containing tag <code>{tag}</code> and its commit
in <code>../{project['id']}</code>.</li>
<li>Save the <a href="{download}" download>original JSON file</a> in the generator root with its filename unchanged.
From that directory run the command below.</li></ol>
<code class="recipe">{e(record['replay'])}</code>
<p>The verifier reruns the approved cases for this function and compares their outcomes.
This answer covers only the two cases above. A replay can match even when a case fails.</p>
<p class="sub">If you obtained the JSON file’s SHA-256 independently, append <code>--expected HASH</code>
using that digest. The answer ID identifies the question and examples, so it cannot serve as the file digest.</p>
<details class="scope"><summary>Source, generator and test identifiers</summary><dl>
<dt>Source Git blob</dt><dd><code>{source['blob']}</code></dd>
<dt>Source file SHA-256</dt><dd><code>{_digest(source['sha256'])}</code></dd>
<dt>Source lines SHA-256</dt><dd><code>{_digest(source['span_sha256'])}</code></dd>
<dt>Generator SHA-256</dt><dd><code>{_digest(generator['sha256'])}</code></dd>
<dt>Test plan SHA-256</dt><dd><code>{_digest(record['plan_sha256'])}</code></dd>
<dt>Container image</dt><dd><code>{e(record['image'])}</code></dd></dl></details></section>
<footer>Answer ID<code>{ident}</code></footer></main></body></html>""".encode()
