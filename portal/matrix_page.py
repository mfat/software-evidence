"""Static reader for independently replayed, generated input combinations."""
from html import escape as e
from pathlib import Path
import re

from .core import DIGEST, OID, PROJECT, require

APPS = {'sshpilot': 'SSH Pilot', 'flickterm': 'Flickterm'}
OUTCOMES = {'pass': 'Passed', 'fail': 'Failed', 'error': 'Run error'}
REPO = 'https://github.com/mfat/software-evidence'

CSS = """
table{width:100%;border-collapse:collapse;font-size:.9rem;font-variant-numeric:tabular-nums}
caption{text-align:left;padding:.45rem 0;color:var(--muted)}
th,td{text-align:left;padding:.35rem .5rem;border-bottom:1px solid var(--line)}
thead th{color:var(--muted);background:#f6f9f7}
tbody th{font-weight:500;color:var(--muted)}
td:last-child,th:last-child{text-align:right}
tr.problem{background:#fff8f2}
.matrix{overflow-x:auto}
.matrix .badge{white-space:nowrap}
article .stamp{margin-top:.75rem}
@media(max-width:520px){th,td{padding:.35rem .2rem}table{font-size:.8rem}.matrix .badge{padding:.14rem .26rem}}
"""


def _table(suite):
    axes = suite['axes']
    headings = ''.join(f'<th scope="col">{e(a["name"])}</th>' for a in axes)
    rows = []
    cases = suite['cases']
    first = cases[0]['inputs']
    control = ''
    for number, case in enumerate(cases, 1):
        indices, status = case['inputs'], case['outcome']
        require(status in OUTCOMES and len(indices) == len(axes) and
                all(type(i) is int and 0 <= i < len(a['values']) for a, i in zip(axes, indices)),
                'Invalid generated input or outcome')
        if not control and indices[0] != first[0] and indices[1:] == first[1:]:
            control = f'Compare rows 1 and {number}. Only the first input changes.'
        cells = ''.join(f'<td>{e(a["values"][i])}</td>' for a, i in zip(axes, indices))
        style = '' if status == 'pass' else ' class="problem"'
        rows.append(f'<tr{style}><th scope="row">{number}</th>{cells}'
                    f'<td><span class="badge {status}">{OUTCOMES[status]}</span></td></tr>')
    require(control, 'Missing single-input control')
    return f'''<div class="matrix"><table><caption>{control}</caption>
<thead><tr><th scope="col">Row</th>{headings}<th scope="col">Result</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>'''


def _article(name, suite, revision):
    key = suite['project']
    path, driver = suite['path'], suite['driver']
    a, b = suite['lines']
    require(re.fullmatch(PROJECT, name) and re.fullmatch(DIGEST, suite['record'])
            and re.fullmatch(r'src/(?:[\w-]+/)*[\w-]+\.(?:py|c)', path, re.ASCII)
            and re.fullmatch(r'probes/matrix_[a-z0-9_]+\.(?:py|c)', driver)
            and type(a) is type(b) is int and 1 <= a <= b, 'Invalid generated test link')
    source = f'https://github.com/mfat/{key}/blob/{suite["commit"]}/{path}#L{a}-L{b}'
    record = f'../architecture/index.html#{key}/release/{suite["record"]}'
    total = len(suite['cases'])
    passed = sum(c['outcome'] == 'pass' for c in suite['cases'])
    require(total > 0, 'Missing generated results')
    if passed == total:
        finding = ''.join(f'<p>{e(text)}</p>' for text in suite['facts'])
    else:
        finding = '<p class="warning">Finding withheld. At least one combination failed or could not run.</p>'
    opened = '' if passed == total else ' open'
    return f'''<article id="{name}"><div class="heading">
<h3><a href="#{name}">{e(suite['question'])}</a></h3>
<span class="badge {'pass' if passed == total else 'fail'}">{passed} of {total} passed</span></div>
{finding}
<details{opened}><summary>Inputs, controls and results</summary>
<p>{e(suite['method'])}</p>{_table(suite)}</details>
<p class="stamp"><strong>Limits</strong> {e(suite['limit'])}</p>
<div class="meta"><a href="{source}">{e(Path(path).name)} · L{a}–{b}</a>
<a href="{REPO}/blob/{revision}/{driver}">Test driver</a>
<a href="{record}">Inspect the original call →</a></div></article>'''


def _section(key, suites, revision):
    selected = [(n, s) for n, s in sorted(suites.items()) if s['project'] == key]
    require(selected and len({(s['tag'], s['commit']) for _, s in selected}) == 1,
            'Expected a single release per application')
    app = selected[0][1]
    commit = app['commit']
    require(re.fullmatch(OID, commit), 'Invalid application revision')
    count = sum(len(s['cases']) for _,s in selected)
    links = ''.join(f'<li><a href="#{e(n)}">{e(s["question"])}</a></li>' for n,s in selected)
    return f'''<section id="{key}"><div class="heading">
<h2>{APPS[key]} <small>{e(app['tag'])}</small></h2>
<a href="https://github.com/mfat/{key}/commit/{commit}">Release {commit[:12]}</a></div>
<details class="replay"><summary>Browse {count} inputs at {len(selected)} code locations</summary>
<ul>{links}</ul></details>
<details class="replay"><summary>Reproduce these tests offline</summary>
<p>Use the linked evidence revision on Linux with Git, Python 3.12 and GCC.
Place a clone of {APPS[key]} containing this release beside the evidence repository.
Run the command from the evidence repository.</p>
<code>python3 -B -m portal.matrix --project {key} --git ../{key}</code></details>
{''.join(_article(n, s, revision) for n, s in selected)}
<a class="top" href="#top">Back to both apps ↑</a></section>'''


def render(report):
    origin, suites = report['origin'], report['suites']
    revision, run, attempt = origin['revision'], origin['run'], origin['attempt']
    require(origin['repo'] == 'mfat/software-evidence' and re.fullmatch(OID, revision)
            and type(run) is type(attempt) is int and min(run, attempt) > 0
            and {s['project'] for s in suites.values()} == set(APPS), 'Unexpected generated report')
    total = sum(len(s['cases']) for s in suites.values())
    passed = sum(c['outcome'] == 'pass' for s in suites.values() for c in s['cases'])
    locations = len({s['record'] for s in suites.values()})
    css = Path(__file__).with_name('investigations.css').read_text(encoding='utf-8') + CSS
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Generated behavior tests · Software evidence</title><style>{css}</style></head>
<body id="top"><header><nav><a href="index.html">← Release investigations</a>
<a href="../architecture/index.html">Architecture</a><a href="generated.json">Results JSON ↓</a></nav></header>
<main><h1>Generated behavior tests</h1>
<p class="intro"><strong>{passed} of {total} input combinations passed</strong> across {locations} code locations.
Each row changes the inputs to a test of selected release code. The release investigation count stays separate.</p>
<p class="intro">Two read-only jobs ran the tests with simulated services. Results appear here only when
the jobs agree. A pass means the code behaved as expected for that row.</p>
<div class="meta"><a href="{REPO}/actions/runs/{run}/attempts/{attempt}">GitHub run {run} · attempt {attempt}</a>
<a href="{REPO}/tree/{revision}">Evidence revision {revision[:12]}</a>
<a href="{REPO}/blob/{revision}/portal/matrix.py">Test runner</a></div>
<nav class="switch"><a href="#sshpilot">SSH Pilot ↓</a><a href="#flickterm">Flickterm ↓</a></nav>
{''.join(_section(k, suites, revision) for k in APPS)}
</main></body></html>'''.encode()
