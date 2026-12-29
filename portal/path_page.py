"""Render an inspected release path and its separate branch comparison without scripts."""
from html import escape as e
from pathlib import Path
import re
from urllib.parse import quote

from .core import OID, require
from .project_identity import validate_origin
from .projects import pin


CSS = """
body{overflow-wrap:anywhere}nav,main{max-width:900px}
nav{flex-wrap:wrap;padding-block:.85rem}a:focus-visible,summary:focus-visible{outline-color:var(--green)}
main a{text-decoration:underline;text-underline-offset:3px}
.revision{margin:1.8rem 0 .8rem}.revision a{font:inherit}
h1{text-wrap:balance;letter-spacing:-.035em}h2{font-size:1.25rem}
p{margin:.45rem 0;max-width:78ch}p code,li code{font-size:.96em}
.answer{margin:1rem 0 1.4rem;padding:1rem 1.2rem;background:var(--pale);border-radius:9px;
 font-size:1.12rem;max-width:none}.answer strong{color:var(--green)}
ol{margin:1rem 0 0;padding:0;counter-reset:route;list-style:none}
li{counter-increment:route;position:relative;padding:0 0 1.2rem 3rem}
li:last-child{padding-bottom:0}
li::before{content:counter(route);position:absolute;left:0;top:0;display:grid;place-items:center;
 width:2rem;height:2rem;border-radius:50%;background:var(--pale);color:var(--green);font-weight:650}
li:last-child::before{color:white;background:var(--green)}
li:not(:last-child)::after{content:'';position:absolute;left:1rem;top:2rem;bottom:0;border-left:1px solid var(--line)}
li p{margin:0 0 .18rem}.role{font-size:.92rem;color:var(--green);margin-right:.55rem}
.citation{font-size:.88rem;color:#3f6057;font-weight:500}.citation .file{padding:0;border:0}
#operation{background:var(--pale);border:0;border-radius:9px;padding:1rem 1.2rem;margin-bottom:1.5rem}
.limits{color:#40574d;margin-top:.9rem}.state{color:var(--green)}
.review_required .state,.changed{color:var(--gold)}details{border-top:1px solid var(--line);margin-top:.65rem}
summary{padding-top:.65rem}summary b{margin-left:.55rem;font-size:.9rem}
.recipe{background:var(--pale);font-size:.9rem}footer{display:flex;flex-wrap:wrap;gap:.6rem 1.2rem}
@media(max-width:500px){li{padding-left:2.6rem}.role{display:block}.answer{font-size:1rem}}
"""


def _citation(root, item):
    path, line, column = item['path'], item['line'], item['column']
    require(path.isprintable() and '\\' not in path and not {'', '.', '..'} & set(path.split('/'))
            and type(line) is int and line > 0 and type(column) is int and column > 0,
            'Invalid path location')
    url = f'{root}/{quote(path)}#L{line}'
    require(item['url'] == url, 'Path citation does not match the release')
    return (f'<a class="citation" href="{e(url)}"><span class="file">{e(path)}</span> · '
            f'line <span class="line">{line}</span>, column <span class="column">{column}</span></a>')


def _step(root, step, following):
    role = step['role']
    label, action = {
        'parameter': ('Parameter', 'receives'),
        'argument': ('Argument', 'passes'),
        'assign': ('Assignment', 'stores the value in'),
        'return': ('Return', 'returns'),
        'use': ('Use', 'passes'),
    }[role]
    receiver = ' as the selected argument' if role == 'use' else ''
    if role == 'argument' and following and following['role'] == 'parameter':
        receiver = f' to <code>{e(following["function"])}</code>'
    return (f'<li><p><strong class="role">{label}</strong> '
            f'<code class="function">{e(step["function"])}</code> {action} '
            f'<code class="name">{e(step["name"])}</code>{receiver}.</p>{_citation(root, step)}</li>')


def _dependency(row):
    status = row['status']
    label = {'modified': 'Modified', 'removed': 'Removed', 'unavailable': 'Unavailable',
             'unchanged': 'Unchanged'}[status]
    style = 'sub' if status == 'unchanged' else 'changed'
    branch = e(row['branch_sha256'] or 'Unavailable')
    return (f'<details><summary><code>{e(row["path"])}</code><b class="{style}">{label}</b></summary>'
            f'<p class="sub">Release SHA-256 · <code>{e(row["sha256"])}</code></p>'
            f'<p class="sub">Comparison SHA-256 · <code>{branch}</code></p></details>')


def _publication(origin):
    validate_origin(origin)
    if origin is None:
        return 'Local run', 'Use the same local generator that produced this record.'
    repo = 'https://github.com/' + origin['repo']
    run = f'{repo}/actions/runs/{origin["run"]}/attempts/{origin["attempt"]}'
    version = f'{repo}/tree/{origin["revision"]}'
    return (f'<a href="{run}">GitHub run {origin["run"]} · attempt {origin["attempt"]}</a>',
            f'Use a trusted copy of <a href="{version}">{e(origin["repo"])} at '
            f'<code>{origin["revision"]}</code></a>.')


def render(record):
    project = pin(record['project'])
    repo = 'https://github.com/' + project['repo']
    commit = project['commit']
    root = f'{repo}/blob/{commit}'
    operation, first = record['operation'], record['steps'][0]
    slot = operation['argument']
    require(type(slot) is int and slot >= 0, 'Expected a positional argument')
    position = {0: 'the first argument', 1: 'the second argument', 2: 'the third argument'}.get(
        slot, f'argument number {slot + 1}')
    route = record['steps']
    steps = ''.join(_step(root, step, following) for step, following in zip(route, route[1:] + [None]))
    review = record['review']
    require(re.fullmatch(OID, review['commit']), 'Invalid branch revision')
    state, note = {
        'review_required': ('Review required', 'A file changed or could not be compared. '
                            'The edit may be unrelated. Check the cited steps before applying this answer to the branch.'),
        'unchanged': ('Unchanged', 'The files used for this explanation have identical contents in both revisions.'),
    }[review['state']]
    files = ''.join(_dependency(d) for d in record['dependencies'])
    run, generator = _publication(record['origin'])
    observed = record['observed_at']
    when = observed.replace('T', ' ').replace('+00:00', ' UTC')
    name, tag = e(project['name']), e(project['tag'])
    css = Path(__file__).with_name('explorer.css').read_text(encoding='utf-8') + CSS
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{name} · Python source path</title><style>{css}</style></head><body>
<header><nav><a class="home" href="index.html">← {name} source report</a>
<a href="#repeat">Repeat the check</a><a class="download" href="path.json" download>Download JSON ↓</a></nav></header>
<main><div class="revision"><strong>{name} {tag}</strong> · Source only ·
<a href="{repo}/tree/{commit}">{e(project['repo'])} at <code>{commit[:12]}</code></a></div>
<h1 class="question">{e(record['question'])}</h1>
<p class="answer">In {tag}, <strong><code>{e(first['name'])}</code></strong> from
<code>{e(first['function'])}</code> reaches {position} of <strong><code>{e(operation['name'])}</code></strong>.</p>
<section><h2>Follow the value</h2><ol role="list">{steps}</ol></section>
<section id="operation"><h2>Where the trace stops</h2>
<p><code class="function">{e(operation['function'])}</code> supplies argument
<span class="argument">{slot}</span> of <code class="name">{e(operation['name'])}</code>, counting from zero.</p>
{_citation(root, operation)}<p class="limits">{e(record['limits'])}</p></section>
<section class="{e(review['state'])}"><h2>Branch comparison</h2>
<p><strong class="state">{state}</strong> · {tag} compared with
<a href="{repo}/tree/{review['commit']}">{e(review['branch'])} at <code>{review['commit'][:12]}</code></a></p>
<p>{note}</p>{files}</section>
<section id="repeat"><h2>Repeat the check</h2><p>{generator} Save <a href="path.json" download>path.json</a>
in the generator directory. Use a local project clone with the release tag and both revisions.</p>
<code class="recipe">{e(record['replay'])}</code></section>
<footer><time datetime="{e(observed)}">{e(when)}</time>{run}
<a href="index.html">Source report</a><a href="path.json">Path JSON</a></footer>
</main></body></html>""".encode()
