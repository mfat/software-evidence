"""Offline reader for automated observations. Render only defined public fields."""
from base64 import b64encode
from collections import Counter
from datetime import date
from hashlib import sha256
from html import escape as e
from pathlib import Path
import re
from urllib.parse import quote

from . import shell
from .agent_page import APPS, REPO, RUNS
from .core import DIGEST, OID, require
from .render import icon

GUIDE = REPO + '/blob/main/AUTOMATIC.md'
LABELS = {'behavior': 'Behavior tested', 'source_only': 'Source only', 'withheld': 'Withheld'}
OUTCOMES = {'pass': 'Passed', 'not_run': 'Not run', 'fail': 'Failed', 'error': 'Run error'}
ADVICE = {'consistent': 'Consistent', 'insufficient': 'Insufficient evidence',
          'revise': 'Revision requested', 'unavailable': 'Unavailable'}
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def _path(path):
    require(isinstance(path, str) and not {'', '.', '..'}.intersection(path.split('/')),
            'Expected a relative source path')
    return quote(path)


def _source(base, line, title):
    require(type(line) is int and line > 0, 'Expected a positive source line')
    return f'<a href="{base}#L{line}">{e(title)}{icon("ext")}</a>'


def _observations(row, source):
    """Keep repeated observations addressable within the exact checked record."""
    if row['status'] == 'withheld':
        return ''
    if 'claims' not in row:
        # Older records predate claim IDs. Preserve their original observations.
        items = ''.join(f'<li>{e(fact)}</li>' for fact in row['findings'])
        return f'<ul class="facts">{items}</ul>' if items else ''
    digest = row['receipt_sha256']
    seen, items = set(), []
    for claim in row['claims']:
        ident, kind, text = claim['id'], claim['kind'], claim['text']
        require(isinstance(ident, str) and re.fullmatch(DIGEST, ident) and ident not in seen
                and type(claim['cited']) is bool and isinstance(text, str) and text.strip()
                and (kind == 'source' or (kind == 'behavior' and row['status'] == 'behavior'
                                          and row['behavior'] == 'pass')),
                'Invalid checked observation')
        seen.add(ident)
        anchor = f'claim-{digest}-{ident}'
        label = 'Local integration test' if row.get('integration') else 'Simulated test'
        scope = (f'<span class="badge behavior">{label}</span>' if kind == 'behavior'
                 else '<span class="badge source_only">Source check</span>')
        cited = '<span>Cited in the draft</span>' if claim['cited'] else ''
        location = _source(source, claim['line'], f"Line {claim['line']}")
        items.append(f'''<li id="{anchor}">
<div class="meta">{scope}{cited}</div>
<p>{e(text)}</p>
<div class="claim-links"><a href="#{anchor}" title="Observation ID {ident}"
aria-label="Permalink for observation {ident}">ID <code>{ident[:12]}</code></a>
{location}<a href="./records/{digest}.json">Checked record</a></div></li>''')
    if not items:
        return ''
    question = row.get('open_question')
    follow_up = f'<p class="follow-up"><strong>Open question</strong> {e(question)}</p>' if question else ''
    return f'<ul class="observations" aria-label="Checked observations">{"".join(items)}</ul>{follow_up}'


def _details(row, source):
    checks = []
    for check in row['checks']:
        location = _source(source, check['line'], f"Line {check['line']}")
        checks.append(f'''<li>{location}<p>{e(check['label'])}</p>
<p class="control"><strong>Control</strong> {e(check['control'])}</p></li>''')
    source_tests = ('<ol>' + ''.join(checks) + '</ol>' if checks else
                    '<p>No source check was recorded.</p>')
    driver = ''
    revision = row['revision']
    if row['driver'] is not None:
        href = f"{REPO}/blob/{revision}/{_path(row['driver'])}"
        driver = f'<a href="{href}">Inspect test code {icon("ext")}</a>'
    app_revision = f"https://github.com/mfat/{row['project']}/commit/{row['commit']}"
    return f'''<details class="proof"><summary>Checks, controls and revisions</summary>
<div class="proof-grid"><div><h4>Source checks</h4>{source_tests}</div>
<div><h4>Behavior test</h4>
<p>{OUTCOMES[row['behavior']]} {driver}</p>
<h4>Second agent’s recommendation</h4>
<p>{ADVICE[row['advisory']]}</p>
<p class="muted">This concerns the draft only. It grants no approval.</p>
<h4>Pinned revisions</h4>
<ul class="revisions">
<li><a href="{app_revision}">App <code>{row['commit'][:12]}</code></a></li>
<li><a href="{REPO}/tree/{revision}">Evidence <code>{revision[:12]}</code></a></li>
</ul></div></div>
<p class="hash">Record SHA-256 <code>{row['receipt_sha256']}</code></p>
</details>'''


def _entry(row):
    key, status, digest = row['project'], row['status'], row['receipt_sha256']
    commit, path = row['commit'], row['path']
    run, attempt = row['run'], row['attempt']
    require(re.fullmatch(DIGEST, digest) and re.fullmatch(DIGEST, row['id'])
            and re.fullmatch(OID, commit) and re.fullmatch(OID, row['revision'])
            and type(run) is type(attempt) is int and min(run, attempt) > 0
            and type(row['current']) is bool and status in LABELS,
            'Invalid automatic record anchor')
    day = date.fromisoformat(row['day'])
    when = f'{day.day} {MONTHS[day.month-1]} {day.year}'
    base = f'https://github.com/mfat/{key}/blob/{commit}/{_path(path)}'
    location = _source(base, row['line'], f"{path} · L{row['line']}")
    workflow = f'{REPO}/actions/runs/{run}/attempts/{attempt}'
    inventory = ''
    release = 'Earlier release'
    if row['current']:
        release = 'Selected release'
        inventory = f'''<a href="../architecture/index.html#{key}/release/{row['id']}">Inspect call</a>'''
    prefix = ''
    if status == 'source_only':
        prefix = '<strong>Behavior not tested.</strong> '
    elif status == 'withheld':
        prefix = '<strong>Awaiting explanation.</strong> '
    return f'''<article id="{digest}" aria-labelledby="title-{digest}">
<div class="meta"><span class="badge {status}">{LABELS[status]}</span>
<time datetime="{day.isoformat()}">{when}</time>
<span>{release} <bdi>{e(row['tag'])}</bdi></span></div>
<h3 id="title-{digest}"><a href="#{digest}"><code>{e(row['symbol'])}</code></a></h3>
<div class="file">{location}</div>
<p class="reason">{prefix}{e(row['reason'])}</p>
{_observations(row, base)}
<div class="limit"><strong>Limits</strong> {e(row['limit'])}</div>
{_details(row, base)}
<div class="links">{inventory}
<a href="{workflow}">Run {run} · attempt {attempt} {icon('ext')}</a>
<a href="./records/{digest}.json" aria-label="Record JSON for {APPS[key]} run {run} attempt {attempt}">{icon('file')} Record JSON</a>
</div></article>'''


def _section(key, rows):
    if rows:
        body = _entry(rows[0])
        if len(rows) > 1:
            n = len(rows) - 1
            label = 'earlier result' if n == 1 else 'earlier results'
            older = ''.join(_entry(r) for r in rows[1:])
            body += f'''<details class="older"><summary>{n} {label} for {APPS[key]}</summary>
{older}</details>'''
    else:
        body = '<p class="empty">No automated result has been recorded for this app yet.</p>'
    return f'''<section id="{key}" aria-labelledby="heading-{key}">
<div class="heading"><h2 id="heading-{key}">{APPS[key]}</h2>
<a href="../architecture/index.html#{key}/release/queue">Open review queue {icon("arrow")}</a></div>
{body}</section>'''


def _summary(entries):
    if not entries:
        return f'''<div class="waiting"><h2>Waiting for the first record</h2>
<p>Results will appear after a workflow saves its checks and the site refreshes.
<a href="{RUNS}">View workflow runs {icon('ext')}</a></p></div>'''
    counts = Counter(r['status'] for r in entries)
    totals = ''.join(f'<li class="{kind}"><strong>{counts[kind]}</strong>{label}</li>'
                     for kind, label in LABELS.items())
    return f'''<ul class="totals" aria-label="Recorded results by evidence type">{totals}</ul>
<p class="caption">Counts include earlier releases and repeat checks of the same call.</p>'''


def _navigation(groups, archive):
    jumps = ''.join(f'<a href="#{key}">{APPS[key]} <span>{len(rows)}</span></a>'
                    for key, rows in groups.items())
    history = ''
    if archive is not None:
        require(re.fullmatch(OID, archive), 'Invalid automatic archive revision')
        history = f'<a href="{REPO}/tree/{archive}">Archive <code>{archive[:12]}</code></a>'
    return f'''<aside>
<nav aria-label="Results by app"><h2>Applications</h2>{jumps}</nav>
<nav aria-label="Explore evidence"><h2>Explore</h2>
<a href="../architecture/index.html">Architecture</a>
<a href="../investigations/index.html">Release investigations</a>
<a href="../agents/index.html">Use your own agent</a>
<a href="{GUIDE}">Replay offline {icon("ext")}</a>{history}</nav>
</aside>'''


@shell.dressed('../', 'evidence')
def render(report) -> bytes:
    """Use the report's newest-first order within each app, including repeats."""
    entries = report['entries']
    groups = {key: [] for key in APPS}
    seen = set()
    for row in entries:
        require(row['project'] in groups and row['receipt_sha256'] not in seen,
                'Unknown app or duplicate automatic receipt')
        seen.add(row['receipt_sha256'])
        groups[row['project']].append(row)
    css = Path(__file__).with_name('automatic.css').read_text(encoding='utf-8')
    digest = b64encode(sha256(css.encode()).digest()).decode()
    sections = ''.join(_section(key, rows) for key, rows in groups.items())
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<title>Automatic evidence · Software evidence</title><style>{css}</style></head>
<body><a href="#main" class="skip">Skip to results</a>
<header><nav aria-label="Site"><a class="home" href="../index.html">{icon('layers')}Software evidence</a>
<a href="{RUNS}">GitHub runs {icon('ext')}</a>
<a class="download" href="./report.json" download="report.json">{icon('down')} Report JSON</a>
</nav></header>
<main id="main">
<h1>Automatic evidence</h1>
<p class="intro">See what automated checks found in SSH Pilot and Flickterm. Each result links to one call
in a specific release. Agent-written explanations stay out of this report.</p>
{_summary(entries)}
<details class="guide"><summary>How to read the results</summary>
<p><strong>Behavior tested</strong> means a fixed test passed with controlled inputs.
Local integration tests use actual software or operating system services. Other tests use stand-ins.
Only the behavior described in that test was checked.</p>
<p><strong>Source only</strong> describes the code. A control changes part of the excerpt to see
whether the check can tell the difference. This check does not run the app.</p>
<p><strong>Withheld</strong> means no finding was published for that call. The record explains why.</p>
<p>When an observation has an ID, select it to link to that result. <strong>Cited in the draft</strong>
identifies the evidence the author used. The second agent reviews the draft separately.</p>
<p>Machine checks and agent recommendations grant no approval.
<a href="{GUIDE}">Learn how to replay a result offline {icon('ext')}</a></p></details>
<div class="layout">{_navigation(groups, report['archive_commit'])}<div>{sections}</div></div>
<footer>These checks apply to the linked code and test inputs. They leave other paths and versions untested.
<a href="#main">Back to results ↑</a></footer>
</main></body></html>'''.encode()
