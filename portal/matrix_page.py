"""Static reader for independently replayed, generated input combinations."""
from html import escape as e
from pathlib import Path
import re

from . import shell
from .case_plans import INTEGRATIONS
from .core import DIGEST, OID, PROJECT, require

APPS = {'sshpilot': 'SSH Pilot', 'flickterm': 'Flickterm'}
OUTCOMES = {'pass': 'Passed', 'fail': 'Failed', 'error': 'Run error'}
REPO = 'https://github.com/mfat/software-evidence'
INTEGRATION_LABELS = {
    'openssh': 'OpenSSH client', 'sockets': 'Local sockets',
    'bus': 'Private D-Bus session', 'guard': 'GLib and file locks',
}
MODES = {
    'integration': ('Local integration tests',
                    'Release code uses real components on Linux with disposable inputs and local services.'),
    'simulation': ('Simulations',
                   'The tests replace selected services with code that records requests and returns preset responses.'),
}
PREREQUISITES = {
    'sshpilot': 'Install the OpenSSH client.',
    'flickterm': 'Install a C compiler (cc), pkg-config, GLib/GIO development files and dbus-run-session.',
}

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
.breakdown{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(19rem,100%),1fr));gap:1rem;margin-top:1.35rem}
.breakdown>div{padding:1rem;background:white;border:1px solid var(--line);border-radius:11px}
.breakdown h2{font-size:1.2rem}
.breakdown p{font-size:.94rem;margin:.6rem 0}
.breakdown a{display:flex;flex-wrap:wrap;justify-content:space-between;column-gap:.6rem;
padding:.6rem 0;border-top:1px solid var(--line);font-size:.92rem;font-weight:620}
.breakdown a:last-child{padding-bottom:0}
.breakdown a span{font-variant-numeric:tabular-nums}
.kind{color:var(--muted);font-weight:620;font-size:.81rem;margin-bottom:.35rem}
.breakdown,.category{scroll-margin-top:1rem}
.category{margin-top:1.8rem;font-weight:730}
.category a{font-size:.9rem;font-weight:530}
.replay code{overflow-wrap:anywhere}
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


def _mode(suite):
    # A generated input does not say which component actually ran. Use the
    # explicit test type on the pinned plan and reject a contradictory driver.
    if 'integration' not in suite:
        require(re.fullmatch(r'probes/matrix_[a-z0-9_]+\.(?:py|c)', suite['driver']),
                'Invalid simulation driver')
        return 'simulation'
    method = suite['integration']
    require(isinstance(method, str) and method in INTEGRATION_LABELS, 'Unknown integration method')
    require((suite['project'], suite['driver']) == INTEGRATIONS.get(method),
            'Integration method and driver disagree')
    return 'integration'


def _summary(suites):
    total = sum(len(s['cases']) for s in suites)
    passed = sum(c['outcome'] == 'pass' for s in suites for c in s['cases'])
    return f'{passed} of {total} passed'


def _breakdown(groups):
    panels = []
    for mode, (title, detail) in MODES.items():
        rows = [(key, s) for key in APPS for _, s in groups[key][mode]]
        if not rows:
            continue
        links = []
        for key, label in APPS.items():
            selected = [s for app, s in rows if app == key]
            if selected:
                count = _summary(selected)
                links.append(f'<a href="#{key}-{mode}" aria-label="{label} {title.lower()}, {count}">'
                             f'{label} ↓ <span>{count}</span></a>')
        suites = [s for _, s in rows]
        panels.append(f'<div id="{mode}"><h2>{title}</h2>'
                      f'<p><strong>{_summary(suites)}</strong> at {len(suites)} code locations</p>'
                      f'<p>{detail}</p>{"".join(links)}</div>')
    return '<div class="breakdown">' + ''.join(panels) + '</div>'


def _article(name, suite, revision):
    key = suite['project']
    path, driver = suite['path'], suite['driver']
    a, b = suite['lines']
    require(re.fullmatch(PROJECT, name) and re.fullmatch(DIGEST, suite['record'])
            and re.fullmatch(r'src/(?:[\w-]+/)*[\w-]+\.(?:py|c)', path, re.ASCII)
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
    kind = ('Local integration · ' + INTEGRATION_LABELS[suite['integration']]
            if 'integration' in suite else 'Simulation')
    return f'''<article id="{name}"><div class="kind">{kind}</div><div class="heading">
<h3><a href="#{name}">{e(suite['question'])}</a></h3>
<span class="badge {'pass' if passed == total else 'fail'}">{passed} of {total} passed</span></div>
{finding}
<details{opened}><summary>Inputs, controls and results</summary>
<p>{e(suite['method'])}</p>{_table(suite)}</details>
<p class="stamp"><strong>Limits</strong> {e(suite['limit'])}</p>
<div class="meta"><a href="{source}">{e(Path(path).name)} · L{a}–{b}</a>
<a href="{REPO}/blob/{revision}/{driver}">Test driver</a>
<a href="{record}">Inspect the original call →</a></div></article>'''


def _section(key, groups, revision):
    selected = [row for rows in groups.values() for row in rows]
    require(selected and len({(s['tag'], s['commit']) for _, s in selected}) == 1,
            'Expected a single release per application')
    app = selected[0][1]
    commit = app['commit']
    require(re.fullmatch(OID, commit), 'Invalid application revision')
    count = sum(len(s['cases']) for _,s in selected)
    by_mode = []
    for mode, rows in groups.items():
        if rows:
            heading = f'{APPS[key]} · {MODES[mode][0].lower()}'
            by_mode.append(f'<div class="heading category" id="{key}-{mode}">'
                           f'<strong>{heading}</strong><a href="#{mode}">Back to totals ↑</a></div>')
            by_mode.extend(_article(n, s, revision) for n, s in rows)
    command = f'python3 -B -m portal.matrix --project {key} --git ../{key}'
    local = (f'<p>Local integration tests only</p><code>{command} --integration-only</code>'
             if groups['integration'] else '')
    links = ''.join(f'<li><a href="#{e(n)}">{e(s["question"])}</a></li>' for n,s in selected)
    return f'''<section id="{key}"><div class="heading">
<h2>{APPS[key]} <small>{e(app['tag'])}</small></h2>
<a href="https://github.com/mfat/{key}/commit/{commit}">Release {commit[:12]}</a></div>
<details class="replay"><summary>Browse {count} inputs at {len(selected)} code locations</summary>
<ul>{links}</ul></details>
<details class="replay"><summary>Reproduce these tests offline</summary>
<p>Use the linked evidence revision on Linux with Git and Python 3.12. {PREREQUISITES[key]}
Place a clone of {APPS[key]} containing this release beside the evidence repository.
Run these commands from the evidence repository.</p>
{local}<p>All generated tests</p><code>{command}</code></details>
{''.join(by_mode)}
<a class="top" href="#top">Back to both apps ↑</a></section>'''


@shell.dressed('../', 'tests')
def render(report):
    origin, suites = report['origin'], report['suites']
    revision, run, attempt = origin['revision'], origin['run'], origin['attempt']
    require(origin['repo'] == 'mfat/software-evidence' and re.fullmatch(OID, revision)
            and type(run) is type(attempt) is int and min(run, attempt) > 0
            and {s['project'] for s in suites.values()} == set(APPS), 'Unexpected generated report')
    total = sum(len(s['cases']) for s in suites.values())
    passed = sum(c['outcome'] == 'pass' for s in suites.values() for c in s['cases'])
    locations = len({s['record'] for s in suites.values()})
    require(locations == len(suites), 'Duplicate generated test location')
    groups = {key: {mode: [] for mode in MODES} for key in APPS}
    for name, suite in sorted(suites.items()):
        groups[suite['project']][_mode(suite)].append((name, suite))
    css = Path(__file__).with_name('investigations.css').read_text(encoding='utf-8') + CSS
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Generated behavior tests · Software evidence</title><style>{css}</style></head>
<body id="top"><header><nav><a href="index.html">← Release investigations</a>
<a href="../architecture/index.html">Architecture</a><a href="generated.json">Results JSON ↓</a></nav></header>
<main><h1>Generated behavior tests</h1>
<p class="intro"><strong>{passed} of {total} input combinations passed</strong> across {locations} code locations.
Two read-only jobs tested each group of inputs in opposite orders. Results appear only when the jobs agree.
A pass applies to the tested input. Release investigations are counted separately.</p>
{_breakdown(groups)}
<div class="meta"><a href="{REPO}/actions/runs/{run}/attempts/{attempt}">GitHub run {run} · attempt {attempt}</a>
<a href="{REPO}/tree/{revision}">Evidence revision {revision[:12]}</a>
<a href="{REPO}/blob/{revision}/portal/matrix.py">Test runner</a></div>
<nav class="switch"><a href="#sshpilot">SSH Pilot ↓</a><a href="#flickterm">Flickterm ↓</a></nav>
{''.join(_section(k, groups[k], revision) for k in APPS)}
</main></body></html>'''.encode()
