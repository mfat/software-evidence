"""Render the two release desktop sessions as an offline, script-free evidence page."""
from collections import Counter
from html import escape as e
from pathlib import Path
import re

from . import shell
from .core import DIGEST, OID, PROJECT, TAG, require

APPS = {'sshpilot': 'SSH Pilot', 'flickterm': 'Flickterm'}
REPO = 'https://github.com/mfat/software-evidence'
LABELS = {'pass': 'Passed', 'fail': 'Failed', 'error': 'Run error', 'not_run': 'Not run'}
UNCONFIRMED = {
    'fail': 'The test did not observe the expected result before it stopped.',
    'error': 'The test could not establish a result.',
    'not_run': 'The runner did not exercise this step.',
}
CSS = """
.totals{display:grid;grid-template-columns:repeat(4,1fr);gap:.65rem;margin:1.25rem 0}
.totals>div{display:flex;align-items:center;gap:.7rem;flex-wrap:wrap;padding:.8rem 1rem;
border:1px solid var(--line);border-radius:10px;font-size:.87rem;font-weight:620}
.totals strong{font-size:1.6rem;font-variant-numeric:tabular-nums;line-height:1.25}
.neutral,.not_run{background:white;color:var(--muted)}
.badge.not_run{background:#eef1ef}
.steps{list-style:none;padding:0;margin:1rem 0}
.steps li{margin:0}
.step{font-size:.83rem;font-weight:650;color:var(--muted);margin:0 0 .4rem}
article p:last-child{margin:0}
.context{font-size:.86rem}
details{margin:.85rem 0}
.replay{padding:1rem;background:white;border:1px solid var(--line);border-radius:10px}
.replay code{font-size:.85rem;overflow-wrap:anywhere}
.replay p:last-child{margin-bottom:0}
.artifact{margin:0 0 1.2rem}
.artifact code{font-size:.84rem}
@media(max-width:580px){.totals{grid-template-columns:1fr 1fr}.totals>div{padding:.65rem .8rem}}
"""


def _step(key, commit, number, case):
    ident, outcome = case['id'], case['outcome']
    path, line = case['path'], case['line']
    require(re.fullmatch(PROJECT, ident) and outcome in LABELS
            and re.fullmatch(r'src/(?:[\w-]+/)*[\w-]+\.(?:py|c|h)', path, re.ASCII)
            and type(line) is int and line > 0, 'Invalid desktop step')
    anchor = f'{key}-{ident}'
    source = f'https://github.com/mfat/{key}/blob/{commit}/{path}#L{line}'
    if outcome == 'pass':
        require(isinstance(case['observation'], str) and case['observation'].strip(),
                'Passed step lacks an observation')
        result = e(case['observation'])
    else:
        result = UNCONFIRMED[outcome]
    return f'''<li><article id="{anchor}">
<div class="heading step"><span>Step {number}</span>
<span class="badge {outcome}">{LABELS[outcome]}</span></div>
<h3><a href="#{anchor}">{e(case['question'])}</a></h3>
<p>{result}</p>
<p class="context"><a href="{source}">Related source · {e(Path(path).name)} · L{line}</a></p>
</article></li>'''


def _section(key, app, revision):
    name = APPS[key]
    tag, commit, asset = app['tag'], app['commit'], app['asset']
    driver = f'probes/desktop_{key}.py'
    cases = app['cases']
    require(re.fullmatch(TAG, tag) and re.fullmatch(OID, commit)
            and re.fullmatch(rf'{key}[-.a-zA-Z0-9_]*-x86_64[.]AppImage', asset)
            and app['driver'] == driver and re.fullmatch(DIGEST, app['driver_sha256'])
            and re.fullmatch(DIGEST, app['sha256']), 'Invalid desktop release or driver')
    require(isinstance(cases, list) and cases and len({c['id'] for c in cases}) == len(cases),
            'Expected distinct desktop steps')
    passed = sum(c['outcome']=='pass' for c in cases)
    checks = ''.join(_step(key, commit, i, c) for i,c in enumerate(cases, 1))
    project = f'https://github.com/mfat/{key}'
    return f'''<section id="{key}">
<div class="heading"><h2>{name} <small>{e(tag)}</small></h2>
<strong>{passed} of {len(cases)} steps passed</strong></div>
<div class="meta"><a href="{project}/releases/tag/{tag}">GitHub release</a>
<a href="{project}/tree/{commit}">Related source {commit[:12]}</a>
<a href="{REPO}/blob/{revision}/{driver}">Test driver</a></div>
<p class="stamp"><strong>Limits</strong> {e(app['limit'])}</p>
<details class="artifact"><summary>Check the AppImage and driver hashes</summary>
<p>Compare the SHA-256 of each file with its value below.</p>
<p>Release asset · {e(asset)}</p><code>{app['sha256']}</code>
<p>Test driver · {driver}</p><code>{app['driver_sha256']}</code></details>
<ol class="steps">{checks}</ol>
<a class="top" href="#top">Back to results ↑</a></section>'''


@shell.dressed('../', 'tests')
def render(report):
    origin, projects = report['origin'], report['projects']
    run, attempt, revision = origin['run'], origin['attempt'], origin['revision']
    require(report['schema']=='software-evidence/desktop/1'
            and origin['repo']=='mfat/software-evidence' and origin['job']=='desktop'
            and re.fullmatch(OID, revision) and type(run) is type(attempt) is int
            and min(run, attempt)>0 and projects.keys()==APPS.keys(), 'Invalid desktop report')
    sections = ''.join(_section(k, projects[k], revision) for k in APPS)
    counts = Counter(c['outcome'] for app in projects.values() for c in app['cases'])
    totals = ''.join(f'<div class="{k if counts[k] else "neutral"}">'
                     f'<strong>{counts[k]}</strong> {label}</div>' for k,label in LABELS.items())
    commands = '\n'.join(f'python3 -B -m portal.desktop --project {k} --appimage /path/to/{projects[k]["asset"]}'
                         for k in APPS)
    css = Path(__file__).with_name('investigations.css').read_text(encoding='utf-8') + CSS
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Linux desktop tests · Software evidence</title><style>{css}</style></head>
<body id="top"><header><nav><a href="../index.html">← Software evidence</a>
<a href="../investigations/generated.html#integration">Integration tests</a>
<a href="report.json" download="report.json">Download JSON ↓</a></nav></header>
<main><h1>Linux desktop tests</h1>
<p class="intro">These checks use the released x86_64 AppImages in disposable desktops.
Two independent GitHub jobs must agree on each step. Each step counts once.</p>
<div class="totals">{totals}</div>
<div class="meta"><a href="{REPO}/actions/runs/{run}/attempts/{attempt}">GitHub run {run} · attempt {attempt}</a>
<a href="{REPO}/tree/{revision}">Evidence revision {revision[:12]}</a>
<a href="{REPO}/blob/{revision}/portal/desktop.py">Runner</a>
<a href="{REPO}/blob/{revision}/probes/desktop_session.py">Desktop controls</a></div>
<p class="stamp">Each pass covers only the stated action and result. Source links provide context.
These tests cannot establish that a binary was built from the linked source.</p>
<details class="replay" id="replay"><summary>How to reproduce the tests</summary>
<p>Use a disposable Linux x86_64 environment with Python 3.12 and Docker.
Inspect the <a href="{REPO}/blob/{revision}/DESKTOP.md">desktop test guide</a> and drivers
at the evidence revision above. Run the commands from that checkout.</p>
<p>Build the test image with network access.</p>
<code>docker build -f probes/desktop.Dockerfile -t software-evidence-desktop probes</code>
<p>For offline replay, replace each file path with your copy of the matching release asset.
To fetch a release online, replace the entire <b>--appimage</b> option and path with <b>--download</b>.</p>
<code>{commands}</code>
<p>Each app runs in a separate Debian 13 container with a private Xvfb display, Openbox window manager
and D-Bus session. The driver sends keys with xdotool and uses synthetic data.
The container can use loopback and has no external network access.</p></details>
<nav class="switch"><a href="#sshpilot">SSH Pilot ↓</a><a href="#flickterm">Flickterm ↓</a></nav>
{sections}</main></body></html>'''.encode()
