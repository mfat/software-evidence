"""Standalone questions for selected release calls and a scoped release history."""
from html import escape as e
from pathlib import Path

from . import answer_page, project_identity, verification_page
from .behavior_page import _path

STYLE = """
nav{gap:1rem}nav a,.links a{padding-block:.45rem}
.revision{gap:.4rem 1rem}
.links{display:flex;flex-wrap:wrap;gap:.2rem 1.25rem;margin-block:1rem}
#gap{padding:1rem 1.1rem;background:#fff6e5;border-left:4px solid #955c07}
#gap strong{color:#744509}.boundary{margin-bottom:1rem}
#verify:target{border-top:3px solid var(--green)}.recipe{margin-block:1rem}
footer{padding:1rem 0 2.4rem;color:var(--dim)}
"""


def question(call):
    symbol, function = call['symbol'], call['function']
    if symbol == 'fopen':
        return 'What file access does this call request?'
    if call['observation']['id'] in ('py.process.shell-on', 'py.process.shell-off'):
        return 'Does this code ask a shell to run the command?'
    return f'What does the {symbol} call in {function} specify?'


def _page(project, title, navigation, body):
    css = ((Path(__file__).with_name('explorer.css')).read_text(encoding='utf-8')
           + answer_page.CSS + verification_page.CSS + STYLE)
    name, tag = e(project['name']), e(project['tag'])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(title)} · {name} {tag}</title><style>{css}</style></head>
<body><header><nav><a class="home" href="../index.html">← Repository reports</a>{navigation}</nav></header>
<main><div class="revision"><strong>{name} · {tag}</strong><a href="https://github.com/{project['repo']}/tree/{project['commit']}">{project['commit']}</a></div>
<h1>{e(title)}</h1>{body}</main></body></html>""".encode()


def source(report, call, collection):
    p = report['project']
    key, commit = p['id'], p['commit']
    ident = call['id']
    obs = call['observation']
    lines = f"L{call['line']}" + (f"-L{call['end']}" if call['end'] != call['line'] else '')
    url = f"https://github.com/{p['repo']}/blob/{commit}/{_path(call['path'])}#{lines}"
    checks, checkout, _ = verification_page.panel(report, 'project')
    command = (f'python3 -m portal projects verify --project {key} --git ../{key} --report report.json'
               + project_identity.replay_options(collection) + f' --id {ident}')
    gap = ('The scanner did not compile or run C code.' if call['language'] == 'c' else
           'The scanner did not execute this call. A separate function test cannot establish its behavior.')
    prefix = {'py.process.shell-on': 'Yes. ', 'py.process.shell-off': 'No. '}.get(obs['id'], '')
    nav = """<a href="#verify">Verify this answer</a><a href="history.html">Release history</a>
<a class="download" href="report.json" download>Report JSON ↓</a>"""
    return _page(p, question(call), nav, f"""
<div class="verdict"><strong>Source observation</strong><p>{prefix}{e(obs['claim'])}</p></div>
<p class="boundary"><b>Limits</b> · {e(obs['limit'])}</p>
<p id="gap"><strong>No runtime test for this call in this report.</strong> {gap}</p>
<section><h2>Check the source</h2>
<p><a href="{url}"><code>{e(call['path'])} · {lines}</code></a> · column {call['column']}</p>
<p>In <code>{e(call['function'])}</code>, find the call to <code>{e(call['symbol'])}</code>.
{e(obs['method'])}</p>
<div class="links"><a href="index.html#{ident}">Find this call in the inventory</a>
<a href="agent.json" download>Download a test proposal request</a></div>
<p class="sub">A proposed test stays separate from measured results.</p></section>
<section id="verify" tabindex="-1"><h2>Verify this answer</h2>
<p>{checkout} Use the Python version and platform shown below.</p>
<p>Put a trusted clone of {e(p['repo'])} with the release tag in <code>../{key}</code>.
Save <a href="report.json" download>report.json</a> in the generator root and run this command there.</p>
<code class="recipe">{e(command)}</code>
<p>A match confirms that the scanner found the same call at the tagged commit. This command runs no target code.</p>
{checks}</section><footer>Source lines SHA-256<code>{call['span_sha256']}</code></footer>""")


def history(report, call, answers, checkpoint):
    """One registered tag. Keep later measurements distinct from a new version."""
    p = report['project']
    root = 'https://github.com/' + p['repo']
    stamp = report['observed_at']
    items = [f'<a href="question-{call["id"]}.html">{e(question(call))}</a>']
    items.extend(f'<a href="answer-{a["id"]}.html">{e(a["question"])}</a>' for a in answers)
    earlier = ''
    if checkpoint:
        date, proof, guide = checkpoint
        earlier = f"""<section><h2>Earlier publication of this tag</h2>
<p>{date} · The same release and source observation were recorded in an earlier run.</p>
<div class="links"><a href="{proof}">Retained results and digests</a>
<a href="{guide}">Rebuild the earlier publication</a></div></section>"""
    return _page(p, 'Release history', '<a href="index.html">Source inventory</a>', f"""
<p class="intro">These questions cover one tagged version. A new scan of the same tag updates
the measurement. It does not add evidence for another release.</p>
<section><h2>{e(p['name'])} {e(p['tag'])}</h2>
<p>Source snapshot · <time datetime="{e(stamp)}">{e(stamp)}</time></p>
<ul>{''.join('<li>' + link + '</li>' for link in items)}</ul>
<p><a href="report.json" download>Source report for this publication</a></p></section>
{earlier}<section><h2>Other versions</h2>
<p>No other tagged version has been checked for these questions here.
<a href="{root}/tags">Browse upstream tags</a> to see other versions of this project.</p></section>""")
