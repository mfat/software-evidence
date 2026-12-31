"""An offline-readable source inventory with optional filtering and deep links."""
from base64 import b64encode
from collections import Counter
import hashlib
from html import escape as e
from pathlib import Path
import re
from urllib.parse import quote

from . import project_identity, verification_page
from .architecture import CATEGORIES, RULES
from .core import DIGEST, OID, PROJECT, require
from .project_agent import request

HERE = Path(__file__).parent
CHANGES = {'added': 'Added', 'modified': 'Modified', 'removed': 'Removed'}
FRESHNESS_CSS = """
.freshness{margin:1rem 0;padding:.7rem 1rem;background:#fff6e5;border-radius:8px;color:#694211;font-size:.92rem}
.freshness time{font-variant-numeric:tabular-nums}.freshness a{text-decoration:underline;text-underline-offset:3px}
"""
CSS = FRESHNESS_CSS + """
body{overflow-wrap:anywhere}
nav{flex-wrap:wrap;padding-block:1rem}
a:hover{text-decoration:underline}
.revlinks{gap:.5rem;display:flex;flex-wrap:wrap}
.revlinks a{padding:.45rem .85rem;border:1px solid var(--line);border-radius:7px;font-size:.91rem}
.revlinks a[aria-current=true]{background:var(--green);color:#fff;border-color:var(--green)}
.intro{max-width:83ch;margin:1rem 0;color:#40574d}
h2{margin-bottom:6px}
h3{margin-top:1.15rem}
.stats{margin:1.25rem 0 1rem;display:grid;grid-template-columns:repeat(4,1fr);gap:.8rem}
.stats div{border:1px solid var(--line);border-radius:9px;padding:.85rem 1rem;color:#455c52;font-size:.93rem}
.stats b{display:block;font-size:1.75rem;letter-spacing:-.04em;color:var(--ink);font-variant-numeric:tabular-nums}
.stats div:last-child b{color:var(--gold)}
.op:target{outline:2px solid var(--green);outline-offset:2px}
.op,section{scroll-margin-top:1rem}
.op .tags{justify-content:flex-end}
.op>summary{grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(0,.47fr) 16px}
.paths{max-height:18rem;overflow:auto;background:var(--pale);padding:0 1rem;margin-top:.6rem;border-radius:7px}
.paths .file{font-size:.9rem;display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:1rem}
.paths .file span{text-align:right}
.filters input{flex-grow:2.6}
.filters select{flex-basis:155px}
.filters label{display:flex;align-items:center;gap:.35rem;font-size:.9rem}
.filters input[type=checkbox]{accent-color:var(--green);margin:0}
.detail a{display:inline-block}
footer{display:flex;gap:.7rem 1.3rem;flex-wrap:wrap}
@media(max-width:700px){
.stats{grid-template-columns:1fr 1fr;gap:.5rem}
.stats div{padding:.55rem .8rem}
.revlinks a{flex:auto;text-align:center}
.paths .file{grid-template-columns:minmax(0,1fr);gap:2px}
.paths .file span{text-align:left}
.op>summary{grid-template-columns:minmax(0,1fr) 18px}
.op>summary>*{grid-column:1}
.op>summary:after{grid-row:1/4;grid-column:2}
.op .tags{justify-content:flex-start}
}
"""


def runtime_scope(report, tests=None):
    """Describe only this release and its optional, separate Python results."""
    langs = sorted({f['language'] for f in report['release']['files'] if not f['skip']})
    count = 0
    if tests is not None:
        count = tests['counts']['functions']
        require('python' in langs and type(count) is int and count > 0, 'Missing Python target')
    return dict(release_languages=langs, source_scan_executed_target=False,
                c_compiled=False, c_executed=False, python_functions_selected=count)


def runtime_note(scope):
    langs, count = scope['release_languages'], scope['python_functions_selected']
    if not langs:
        return '<p><strong>No readable release files.</strong> Runtime behavior is untested.</p>'
    if count:
        target = 'one selected Python function' if count == 1 else f'{count} selected Python functions'
        note = (f'<strong>Separate tests cover {target} in isolation.</strong> '
                'They did not run the full application.')
        if 'c' in langs:
            note += ' No C code was compiled or run in these tests.'
    else:
        label = ' and '.join({'python':'Python','c':'C','javascript':'JavaScript','typescript':'TypeScript'}[lang] for lang in langs)
        note = f'<strong>{label} source only.</strong> '
        if 'c' in langs:
            note += 'The scanner did not compile or run C code. '
        if 'python' in langs:
            note += 'The scanner did not import or run the project’s Python code. '
        note += 'Runtime behavior is untested.'
    return f'<p>{note}</p>'


def freshness(report):
    """Only a successful refresh can replace this static snapshot."""
    checked = project_identity.timestamp(report['snapshot']['checked_at'])
    require(checked == report['observed_at'], 'Wrong snapshot time')
    readable = checked.replace('T', ' ').replace('+00:00', ' UTC')
    origin = report['origin']
    project_identity.validate_origin(origin)
    runs = ''
    if origin:
        runs = f' <a href="https://github.com/{e(origin["repo"])}/actions">Latest publisher runs</a>'
    return (f'<div class="freshness">Last successful source check · <time datetime="{checked}">{readable}</time><br>'
            '<strong>Current freshness unknown.</strong> This snapshot cannot show whether a later refresh failed.'
            f'{runs}</div>')


def _link(repo, commit, path):
    require(all(p not in ('', '.', '..') for p in path.split('/')), 'Invalid path')
    return f'{repo}/blob/{commit}/{quote(path)}'


def _call(row, root, commit, verify, change, selected=None):
    ident = row['id']
    start, end, col = row['line'], row['end'], row['column']
    require(re.fullmatch(DIGEST, ident) and re.fullmatch(DIGEST, row['span_sha256'])
            and all(type(x) is int and x > 0 for x in (start, end, col)) and start <= end,
            'Invalid source anchor')
    lines = f'L{start}' + (f'-L{end}' if end != start else '')
    path, cat, rule = row['path'], row['category'], row['rule']
    obs = row['observation']
    if obs is None:
        state = 'unresolved'
        badge = '<span class="review">Unresolved</span>'
        content = '<p>The scanner recognized this call but has no specific observation about it. Inspect the arguments and the surrounding function.</p>'
    else:
        state = 'matched'
        badge = '<span>Source match</span>'
        content = (f'<p><strong>{e(obs["claim"])}</strong></p><p>{e(obs["method"])}</p>'
                   f'<p class="muted">{e(obs["limit"])}</p>')
    if change:
        badge += f'<span class="un">{CHANGES[change]}</span>'
    source = _link(root, commit, path)
    expand = ' open' if ident == selected else ''
    question = f'<a href="question-{ident}.html">Read the answer</a>' if expand else ''
    return f"""<details class="op" id="{ident}" data-category="{e(cat)}" data-state="{state}" data-change="{change}"{expand}>
<summary><span><code>{e(row['symbol'])}</code><small>{e(row['function'])}</small></span>
<span><b>{e(CATEGORIES.get(cat,cat))}</b><small>{e(path)} · {lines}</small></span>
<span class="tags">{badge}</span></summary>
<div class="detail">{content}
<p class="muted">Detection rule <b>{e(rule)}</b> · {e(RULES.get(rule,''))}</p>
<div class="source"><a href="{source}#{lines}">{e(path)} · {lines} · column {col}</a>
<a href="#{ident}">Link to this call</a>{question}</div>
<details class="next-check"><summary>Verify this call</summary>
<p class="hash">Source lines SHA-256 · {row['span_sha256']}</p>
<code class="recipe">{verify} --id {ident}</code></details></div></details>"""


def _revision(key, title, revision, changes, root, verify, selected=None):
    counts = revision['counts']
    files, calls, commit = revision['files'], revision['calls'], revision['commit']
    actions = Counter(c['category'] for c in calls)
    by_path = Counter(c['path'] for c in calls)
    paths = []
    for f in files:
        path = f['path']
        count = by_path[path]
        state = ('Skipped · ' + e(f['skip']) if f['skip'] else
                 f'{count:,} call' + ('' if count == 1 else 's'))
        if path in changes:
            state = CHANGES[changes[path]] + ' · ' + state
        paths.append(f'<div class="file"><a href="{_link(root,commit,path)}">{e(path)}</a><span>{state}</span></div>')
    summary = ''.join(f'<div><b>{counts[k]:,}</b>{label}</div>' for k,label in (
        ('read','Files read'), ('calls','Calls detected'), ('matched','Source matches'), ('unresolved','Unresolved')))
    options = ''.join(f'<option value="{e(k)}">{e(CATEGORIES.get(k,k))} ({n:,})</option>'
                      for k,n in sorted(actions.items()))
    rows = ''.join(_call(c,root,commit,verify,changes.get(c['path'],''),selected) for c in calls)
    if not rows:
        rows = '<p>No supported calls were detected in the files read.</p>'
    return f"""<section id="{key}" aria-labelledby="{key}-heading">
<h2 id="{key}-heading">{title}</h2>
<div class="revision"><a href="{root}/tree/{commit}">{commit}</a></div>
<div class="stats">{summary}</div>
<p class="sub">A source match describes a specific pattern in the code. Unresolved calls need more context. Neither count measures runtime coverage or indicates how safe the app is.</p>
<details class="scope"><summary>View all files · {counts['files']:,} in scope · {counts['skipped']:,} skipped</summary>
<div class="paths">{''.join(paths) or '<p>No files in scope.</p>'}</div></details>
<h3>Inspect calls</h3>
<div class="filters" hidden>
<input type="search" aria-label="Search function, file or API" placeholder="Search function, file or API">
<select aria-label="Category" class="category"><option value="">All categories</option>{options}</select>
<select aria-label="Source observation" class="state"><option value="">All calls</option>
<option value="matched">Source matches</option><option value="unresolved">Unresolved</option></select>
<label><input type="checkbox">Changed files only</label><button type="button">Reset</button></div>
<p class="caption" role="status">Expand a call to see its source and verification command.</p>
{rows}<p class="sub" hidden>No calls match these filters.</p>
<a class="top" href="#top">Back to overview ↑</a></section>"""


def render(report,tests=None,answers=(),*,collection=None,selected=None,declaration=False):
    project, snap = report['project'], report['snapshot']
    key, repo, name = project['id'], project['repo'], e(project['name'])
    release, branch = project['commit'], snap['commit']
    require(re.fullmatch(PROJECT,key) and re.fullmatch(r'[a-zA-Z0-9_-]+/(?!\.{1,2}$)[a-zA-Z0-9._-]+',repo)
            and re.fullmatch(OID,release) and re.fullmatch(OID,branch)
            and release == report['release']['commit'] and branch == report['branch']['commit'],
            'Unexpected project or source revision')
    root = 'https://github.com/' + repo
    registry = project_identity.replay_options(collection)
    hint = ('Compare the release and paths with your trusted registration.' if registry else
            'If your trusted registration is in the standard location, add <code>--registry data/projects</code> to check the release and paths.')
    disclosure = ('This scan runs no application tests. The publisher’s <a href="trust.md">TRUST.md</a> '
                  'identifies this source report and makes no assessments.' if declaration else
                  'This scan runs no application tests and issues no TRUST.md declaration.')
    verify = f'python3 -m portal projects verify --project {key} --git ../{key} --report report.json{registry}'
    if not snap.get('latest_tag'):
        status = 'Latest GitHub release unknown.'
    else:
        require(re.fullmatch(OID,snap['latest_commit']), 'Invalid latest release')
        current = (snap['latest_tag'],snap['latest_commit']) == (project['tag'],release)
        status = (f'Latest GitHub release at that check <a href="{root}/tree/{snap["latest_commit"]}">'
                  f'{e(snap["latest_tag"])}</a> · ' + ('Matches selected tag.' if current else
                  'Differs from the selected tag. This report keeps the original release pin.'))
    scope = runtime_scope(report, tests)
    badge = 'Source scan and Python tests' if tests is not None else 'Source only'
    runtime=''
    if tests is not None:
        counts=tests['counts']
        runtime=(f'<p class="sub"><a class="download" href="behavior.html">Behavior tests · '
                 f'{counts["pass"]} of {counts["cases"]} passed →</a> '
                 '<a href="behavior.json">Results JSON</a></p>')
    if answers:
        require(all(re.fullmatch(DIGEST,a['id']) and a['project']==project for a in answers),
                'Unexpected answer link')
        links=''.join(f'<li><a href="answer-{a["id"]}.html">{e(a["question"])}</a> · '
                      f'<a href="answer-{a["id"]}.json" download>JSON</a></li>' for a in answers)
        runtime+=f'<div><h2>Answers you can reproduce</h2><ul>{links}</ul></div>'
    if 'source_path' in report:
        record = report['source_path']
        review = ' · Branch needs review' if record['review']['state']=='review_required' else ''
        runtime += (f'<h2>Follow a value across files</h2><p><a href="path.html">{e(record["question"])}</a>'
                    f' · <a href="path.json">Path JSON</a>{review}</p>')
    if 'review' in report:
        goal = e(report['review']['profile'].get('goal','Project purpose awaits owner review.'))
        runtime = (f'<h2>Project purpose</h2><p>{goal}</p><p><a class="download" href="review.html">'
                   'Review features, tests, risks and design →</a></p>') + runtime
    packet = request(report, selected)
    if selected:
        runtime = (f'<p class="sub"><a href="question-{selected}.html">Selected source question</a> · '
                   '<a href="history.html">Release history</a></p>') + runtime
    agent_label = 'Download agent request' if packet['record'] else 'Empty agent queue'
    agent = (f'<p>Use the agent request to propose a test for <a href="#{packet["record"]["id"]}">'
             'this release call</a>. This request is for a written suggestion only. The page sends nothing to an agent. The suggestion stays local and untested.</p>'
             if packet['record'] else '<p>No release call is available for an agent request.</p>')
    if 'python' in scope['release_languages']:
        agent += f"""<p>To ask an agent for test inputs and predicted answers, start with a supported Python function.
The following command lists candidates without executing them. Use the matching registration in the generator.</p>
<code class="recipe">python3 -m portal behavior candidates --project {key} --git ../{key}{registry}</code>"""
    changes = {path:k for k in CHANGES for path in report['changes'][k]}
    stats = ' · '.join(f'{len(report["changes"][k]):,} {k}' for k in CHANGES)
    files = ''.join(f'<div class="file"><a href="{_link(root,release if k=="removed" else branch,path)}">'
                    f'{e(path)}</a><span>{CHANGES[k]}</span></div>' for path,k in sorted(changes.items()))
    tag, ref = e(project.get('tag') or release[:12]), e(snap['branch'])
    label = 'Local HEAD' if ref=='HEAD' else f'Default branch · {ref}'
    compared = 'local HEAD' if ref=='HEAD' else 'default branch'
    titles = {'release':f'Selected tag · {tag}', 'branch':label}
    if release == branch:
        titles = {'release':f'Selected tag · {tag} and {label}'}
    links = ''.join(f'<a href="#{k}">{v}</a>' for k,v in titles.items())
    views = ''.join(_revision(k,v,report[k],changes,root,verify,selected) for k,v in titles.items())
    css = (HERE/'explorer.css').read_text(encoding='utf-8') + CSS + verification_page.CSS
    js = (HERE/'project_page.js').read_text(encoding='utf-8')
    digest = b64encode(hashlib.sha256(js.encode()).digest()).decode()
    checks,checkout,_ = verification_page.panel(report,'project')
    roots = 'Repository root' if project['roots']==['.'] else ', '.join(map(e,project['roots']))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<title>{name} · Source inventory</title><style>{css}</style></head><body id="top">
<header><nav><a href="../index.html" class="home">← Repository reports</a>
<a href="agent.json" download>{agent_label} ↓</a><a class="download" href="report.json" download>Report JSON ↓</a></nav></header>
<main><div class="row heading"><h1>{name}</h1><span class="tags"><span>{badge}</span></span></div>
<div class="revision"><a href="{root}">{repo}</a></div>
<p class="intro">Explore where the code calls external services and system APIs.
{disclosure}</p>
{runtime_note(scope)}
{freshness(report)}
<p class="sub">Selected tag <a href="{root}/tree/{release}">{tag}</a> · {status}</p>{runtime}
<details class="scope"><summary>Changes from release to {compared} · {stats}</summary>
<p>These counts cover files in scope. A change to a file can leave individual calls untouched.</p>
<div class="paths">{files or '<p>No file differences in scope.</p>'}</div></details>
{checks}
<details class="scope"><summary>Scope and how to verify</summary>
<p>Selected paths · {roots}</p>
<p>Python, C, JavaScript and TypeScript sources are eligible. The scan excludes tests, test, scripts, .venv, venv, node_modules and __pycache__ directories.</p>
<p>The scanner checks Python and optional Tree-sitter syntax trees and direct C calls in source files and headers. It can include inactive branches, miss indirect calls or mistake a method name for an unrelated API. Files with no matches and skipped files appear in each file list.</p>
<p>{checkout} Use the recorded operating system, architecture and Python version.
Save <a href="report.json" download>report.json</a> in the generator root. Use a local Git clone in <code>../{key}</code> with the selected tag and both commits.
{hint}
To check one call, expand its verification instructions.</p>
<code class="recipe">{verify}</code>{agent}</details>
<div class="revlinks">{links}</div>{views}
<footer><a href="../index.html">Repository reports</a><a href="report.json">Report JSON</a><a href="agent.json">Agent JSON</a></footer>
</main><script>{js}</script></body></html>""".encode()
