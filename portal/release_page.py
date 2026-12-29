"""Static views of one question's publication history and its individual records."""
from html import escape as e
import re

from .core import DIGEST, require


# Keep these pages self-contained. A change to the main site's theme must not
# change a previously published page or make it depend on a newer asset.
CSS = """
:root{font:16px/1.55 system-ui,sans-serif;color:#172c24;--green:#105f49;--line:#dce6e1;--muted:#536960}
*{box-sizing:border-box}body,h1,h2,h3,p,dl,dd{margin:0}body{overflow-wrap:anywhere}
header{border-bottom:1px solid var(--line)}nav,main{width:min(92%,880px);margin:auto}
nav,.row,.links{display:flex;align-items:center;flex-wrap:wrap;gap:.6rem 1rem}
nav,.row{justify-content:space-between}nav{padding:1rem 0}main{padding:1.8rem 0 3rem}
a{color:var(--green);font-weight:600;text-underline-offset:3px}a:hover{text-decoration-thickness:2px}
a:focus-visible{outline:3px solid var(--green);outline-offset:3px}
h1{font-size:clamp(1.6rem,4vw,2.25rem);line-height:1.15;letter-spacing:-.035em;text-wrap:balance;margin:.5rem 0 1.4rem}
h2{font-size:1.2rem;letter-spacing:-.02em}h3{font-size:1rem}p{max-width:76ch;margin:.5rem 0}
section,article{border-top:1px solid var(--line);padding:1.15rem 0}
.sub,dt,nav,.links{font-size:.91rem}.sub,dt{color:var(--muted)}
.demo,.note{padding:.9rem 1.1rem;border-radius:.5rem;margin:0 0 1.3rem}
.demo{background:#fff6e5;color:#704711;font-size:.93rem;max-width:none}
.note{background:#f1f7f4;border:0}.note p:last-child{margin-bottom:0}
.statement{font-size:1.08rem}.links{margin-top:.9rem}.badge{font-size:.86rem;color:var(--green);
 background:#e7f4ec;border-radius:.4rem;padding:.2rem .55rem}
.warn{color:#7c4211;background:#fff2da}code{font: .88rem/1.55 ui-monospace,monospace;white-space:pre-wrap}
.pair,.files{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;margin:1rem 0}
.pair article{border:1px solid var(--line);padding:1rem;border-radius:.6rem}
dt{margin-top:.6rem}.files{padding:0;list-style:none;gap:.5rem 1rem}
.files a{display:block;padding:.55rem .8rem;background:#f3f8f5;border-radius:.45rem}
.files code{font-weight:400;color:var(--muted)}footer{border-top:1px solid var(--line);padding-top:.75rem}
@media(max-width:620px){.pair,.files{grid-template-columns:1fr}main{padding-top:1rem}}
"""


def _page(title, nav, body, demo):
    banner = ('<p class="demo"><strong>Publication rehearsal.</strong> '
              'The publisher may correct the original wording. Check the release history for updates.</p>'
              if demo else '')
    robots = '<meta name="robots" content="noindex">' if demo else ''
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">{robots}
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(title)}</title><style>{CSS}</style></head><body>
<header><nav>{nav}</nav></header><main>{banner}{body}</main></body></html>""".encode()


def _id(value):
    require(isinstance(value, str) and re.fullmatch(DIGEST, value), 'Invalid release record ID')
    return value


def _time(value):
    text = value.replace('T', ' ').replace('+00:00', ' UTC').replace('Z', ' UTC')
    return f'<time datetime="{e(value)}">{e(text)}</time>'


def _badge(status):
    label = {'supported': 'Test pair passed', 'failed': 'Expectation failed', 'error': 'Run error',
             'pass': 'Passed', 'fail': 'Failed', 'unavailable': 'Unavailable'}[status]
    style = 'badge' if status in ('supported', 'pass') else 'badge warn'
    return f'<strong class="{style}">{label}</strong>'


def _dates(row):
    return (f'<p class="sub">Published {_time(row["published_at"])} · '
            f'Tested {_time(row["observed_at"])}</p>')


def _kind(row):
    return {'release': 'Original', 'correction': 'Correction'}[row['kind']]


def _summary(row, corrections):
    root = 'versions/' + _id(row['id']) + '/'
    links = f'<a href="{root}index.html">View evidence</a><a href="{root}record.json">Record JSON</a>'
    reason = ''
    if row['kind'] == 'correction':
        prior = _id(row['corrects'])
        links += f'<a href="versions/{prior}/index.html">Read the previous wording</a>'
        reason = f'<p><strong>Why it changed</strong> · {e(row["reason"])}</p>'
    replaced = row['id'] in corrections
    if replaced:
        target = _id(corrections[row['id']])
        links += f'<a href="versions/{target}/index.html">Read the correction</a>'
    label = _kind(row) + (' · Superseded' if replaced else '')
    return f"""<article><div class="row"><h2>{e(row['tag'])} · {label}</h2>{_badge(row['status'])}</div>
{_dates(row)}<p class="statement">{e(row['statement'])}</p>{reason}
<div class="links"><code>{e(row['commit'][:12])}</code>{links}</div></article>"""


def index(catalog):
    project = catalog['project']
    name = project['name']
    rows = catalog['entries']
    corrections = {r['corrects']: r['id'] for r in rows if r['kind'] == 'correction'}
    history = ''.join(_summary(r, corrections) for r in reversed(rows))
    missing = ''.join(
        f'<article><div class="row"><h2>{e(tag)}</h2>{_badge("unavailable")}</div>'
        '<p>There is no archived evidence for this release.</p></article>'
        for tag in catalog['missing'])
    nav = f'<strong>{e(name)} · Release history</strong><a href="catalog.json">Catalog JSON</a>'
    if 'comparison' in catalog:
        nav += '<a href="compare.html">Compare releases</a>'
    return _page(name + ' · Release history', nav, f"""
<p class="sub">{e(project['repo'])}</p><h1>{e(catalog['question'])}</h1>
<p>Publisher statements appear newest first. Each test result describes the original example and control.
A correction leaves the original evidence available.</p>{history}{missing}""", catalog['demo'])


def _case(case):
    label = 'Control' if case['control'] else 'Example'
    return f"""<article><div class="row"><h3>{label}</h3>{_badge(case['outcome'])}</div>
<dl><dt>Synthetic input</dt><dd><code>{e(case['input'])}</code></dd>
<dt>Expected return value</dt><dd><code>{e(case['expected'])}</code></dd></dl></article>"""


def detail(entry, answer, *, demo=False):
    project, source = answer['project'], answer['source']
    require((entry['tag'], entry['commit'], entry['status'], entry['observed_at']) ==
            (project['tag'], project['commit'], answer['status'], answer['observed_at']),
            'Release page and answer disagree')
    revision = f"{project['name']} {entry['tag']} · {_kind(entry)}"
    nav = ('<a href="../../index.html">← Release history and later corrections</a>'
           '<a href="record.json">Record JSON</a>')
    correction = ''
    if entry['kind'] == 'correction':
        correction = (f'<p><strong>Why it changed</strong> · {e(entry["reason"])}</p>'
                      f'<a href="../{_id(entry["corrects"])}/index.html">Read the previous wording</a>')
    files = [('record', 'Publication record'), ('answer', 'Tested answer'), ('plan', 'Test definition'),
             ('result', 'Test results'), ('source', 'Source citation'), ('report', 'Source report'),
             ('request', 'Example request'), ('reply', 'Proposed examples')]
    links = ''.join(f'<li><a href="{key}.json">{label} · <code>{key}.json</code></a></li>'
                    for key, label in files)
    return _page(revision, nav, f"""
<p><strong>{e(revision)}</strong></p>{_dates(entry)}<h1>{e(answer['question'])}</h1>
<section class="note"><h2>Publisher statement</h2>
<p class="statement">{e(entry['statement'])}</p>{correction}</section>
<section><div class="row"><h2>Recorded test result</h2>{_badge(answer['status'])}</div>
<p>{e(answer['answer'])}</p><p class="sub"><strong>Limits</strong> · {e(answer['limit'])}</p>
<p>The test called <code>{e(source['function'])}</code> in isolation.
<a href="source.json">{e(source['path'])} · lines {e(str(source['line']))}-{e(str(source['end']))}</a></p>
<div class="pair">{''.join(_case(c) for c in answer['cases'])}</div>
<p class="sub">A pass means the return value and type matched the prediction.</p></section>
<section><h2>Archived files</h2><p>{e(project['repo'])} at <code>{e(entry['commit'])}</code></p>
<ul class="files">{links}</ul></section>
<footer class="sub">Publication ID · <code>{_id(entry['id'])}</code></footer>""", demo)
