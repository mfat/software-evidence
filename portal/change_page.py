"""A script-free comparison. Keep archived tests separate from the public issue trail."""
from html import escape as e
import re
from urllib.parse import quote

from . import shell
from . import projects
from .behavior_page import _path
from .core import OID, require
from .release_page import CSS, _badge, _id, _time


_STYLE = CSS + """
h1{margin:.2rem 0 1rem}h2{font-size:clamp(1.3rem,3vw,1.6rem);line-height:1.25;text-wrap:balance}
h3{font-size:1.08rem}.kicker{font-weight:650;color:var(--green);font-size:.9rem;margin:0 0 .5rem}
section{padding-block:1.6rem}.jump{display:flex;gap:.6rem 1.2rem;flex-wrap:wrap;margin:1rem 0}
article p:last-child{margin-bottom:0}.pair article{display:flex;flex-direction:column;align-items:stretch}
.pair article .links{margin-top:auto;padding-top:.7rem}p.warn,div.warn{padding:.85rem 1.1rem;border-radius:.5rem;margin:1rem 0}
div.warn ul{margin:.5rem 0;padding-inline-start:1.3rem}div.warn p{margin-bottom:0}
div.warn .sub,div.warn li::marker{color:#664319}div.warn .sub a{display:inline-block}
details{margin:.7rem 0}summary{cursor:pointer;font-weight:600;color:var(--green)}
summary:focus-visible{outline:3px solid var(--green);outline-offset:3px}
ol{padding-left:1.4rem}li{margin:.45rem 0}li::marker{color:var(--muted)}
.trail{counter-reset:step;list-style:none;padding:0;margin:1.4rem 0 1rem}
.trail>li{position:relative;counter-increment:step;padding:0 0 1.25rem 2.7rem;margin:0}
.trail>li::before{content:counter(step);content:counter(step) / "";position:absolute;left:0;top:-.12rem;display:grid;place-items:center;
 width:1.9rem;height:1.9rem;border-radius:50%;background:#e7f4ec;font-weight:650;color:var(--green)}
.trail>li:not(:last-child)::after{content:"";position:absolute;left:.94rem;top:1.78rem;bottom:.12rem;
 border-left:1px solid var(--line)}
.trail>li:last-child{padding-bottom:0}.trail p,.trail .links,.trail details{margin:.25rem 0 0}
.trail summary{font-size:.92rem}.command{padding:.85rem;display:block;background:#f1f7f4}
@media(max-width:500px){.trail>li{padding-left:2.35rem}.sub{font-size:.875rem}}
"""


def _commit(value):
    require(re.fullmatch(OID, value), 'Expected a pinned commit')
    return value


def _observation(root, side):
    tag = e(side['tag'])
    header = f'<div class="row"><h3>{tag}</h3>{_badge(side["status"])}</div>'
    if side['status'] == 'unavailable':
        return f'<article>{header}<p>No archived observation for this tag.</p></article>'
    source = side['source']
    path, first, last = source['path'], source['line'], source['end']
    commit = _commit(side['commit'])
    url = f'{root}/blob/{commit}/{_path(path)}#L{first}-L{last}'
    require(type(first) is type(last) is int and 0 < first <= last and source['url'] == url,
            'Source citation differs from the selected release')
    original, latest = _id(side['original']), _id(side['latest'])
    links = f'<a href="versions/{original}/index.html">Original evidence</a>'
    if latest != original:
        links += f'<a href="versions/{latest}/index.html">Correction</a>'
    results = ''.join(f'<p class="row">{"Control" if c["control"] else "Example"}'
                      f'{_badge(c["outcome"])}</p>' for c in side['cases'])
    return f"""<article>{header}<p class="sub">Tested {_time(side['observed_at'])}</p>
<p><code>{e(source['function'])}</code><br><a href="{e(url)}"><code>{e(path)} · L{first}–{last}</code></a></p>
{results}<p><strong class="sub">Publisher statement</strong><br>{e(side['statement'])}</p>
<div class="links">{links}</div></article>"""


def _measurements(root, pair):
    summary = {
        'same': 'The example and control each had the same outcome in both releases.',
        'changed': 'At least one outcome changed for the same example and control.',
        'not_comparable': 'The tests differ or a run had an error. The outcomes cannot be compared.',
        'unavailable': 'The archive lacks evidence for at least one release.',
    }[pair['outcomes']]
    sides = [pair['before'], pair['after']]
    cards = ''.join(_observation(root, s) for s in sides)
    limits = dict.fromkeys(s['limit'] for s in sides if s['status'] != 'unavailable')
    scope = ''.join(f'<p class="sub">{e(limit)}</p>' for limit in limits)
    review = ''
    if pair['review']:
        labels = ', '.join(e(r['dependency'].replace('_', ' ')) for r in pair['review'])
        review = f'<p class="warn"><strong>Open review</strong> · Check changes to {labels}.</p>'
    elif pair['outcomes'] != 'unavailable':
        summary += ' The tracked test dependencies are unchanged.'
    return f"""<section id="tests"><p class="kicker">Archived tests · {e(sides[0]['tag'])} → {e(sides[1]['tag'])}</p>
<h2>{e(pair['question'])}</h2><p>{summary}</p>{review}<div class="pair">{cards}</div>
{scope}</section>"""


def _link(url, expected, label):
    require(url == expected, 'Citation differs from the pinned record')
    return f'<a href="{e(expected)}">{e(label)}</a>'


def _source(root, commit, anchor, label):
    first, last = anchor['lines']
    require(type(first) is type(last) is int and 0 < first <= last, 'Invalid citation')
    url = f'{root}/blob/{_commit(commit)}/{_path(anchor["path"])}#L{first}-L{last}'
    lines = f'L{first}' if first == last else f'L{first}–{last}'
    return _link(anchor['url'], url, f'{label} · {lines}')


def _release(root, row):
    tag = projects._tag(row['tag'])
    return _link(row['url'], f'{root}/releases/tag/{quote(tag, safe="")}', tag)


def _issue(root, trace):
    issue, fix = trace['issue'], trace['fix']
    number = issue['number']
    require(type(number) is int and number > 0, 'Invalid issue number')
    ticket = _link(issue['url'], f'{root}/issues/{number}', f'Issue #{number}')
    commit = _commit(fix['commit'])
    change = _link(fix['url'], f'{root}/commit/{commit}', f'Commit {commit[:12]}')
    rows = trace['releases']
    require(len(rows) >= 2 and rows[-1]['contains'] is True and
            all(r['contains'] is False for r in rows[:-1]), 'Expected the first containing release')
    previous, first = rows[-2:]
    tag = e(first['tag'])
    before = _source(root, previous['commit'], trace['before'], f'{previous["tag"]} source')
    anchors = ''.join(_source(root, first['commit'], item['release'], f'{first["tag"]} source')
                      for item in trace['changes'])
    changes = ''.join(_source(root, commit, item['fix'], item['fix']['path']) for item in trace['changes'])
    listing = ''.join(f'<li>{_release(root, r)} · {_time(r["published_at"])} · '
                      f'<a href="{root}/tree/{_commit(r["commit"])}"><code>{r["commit"][:12]}</code></a> · '
                      f'{"Contains commit" if r["contains"] else "Commit absent"}</li>' for r in rows)
    test = trace['regression']
    regression = 'No regression test is cited for this change.'
    if test is not None:
        require(test['status'] == 'not_run', 'Expected source evidence only')
        changes += _source(root, commit, test['fix'], test['fix']['path'])
        regression = (_source(root, first['commit'], test['release'], test['name']) +
                      f' is present in {tag}. This check did not run it.')
    review = ''
    if trace['review']:
        items = []
        for item in trace['review']:
            path = item['dependency']
            refs = []
            for row, key in ((previous, 'before_sha256'), (first, 'after_sha256')):
                if item.get(key):
                    url = f'{root}/blob/{_commit(row["commit"])}/{_path(path)}'
                    refs.append(f'<a href="{e(url)}">{e(row["tag"])}</a>')
            items.append(f'<li><code>{e(path)}</code> · {" → ".join(refs)}</li>')
        diff = f'{root}/compare/{previous["commit"]}...{first["commit"]}'
        review = f"""<div class="warn"><strong>Open review</strong> · Changed files
<ul>{''.join(items)}</ul>
<p class="sub">The comparison covers whole files. A change can be unrelated to this question.
<a href="{diff}">See all edits between releases</a></p></div>"""
    return f"""<section id="issue"><p class="kicker">Source history · {e(previous['tag'])} → {tag}</p>
<h2>{e(trace['question'])}</h2><p class="sub">{e(trace['component'])} · Checked {_time(trace['observed_at'])}</p>
<ol class="trail" role="list"><li><strong>Public report</strong> · {ticket}<p>{e(issue['summary'])}</p></li>
<li><strong>Change</strong> · {change}<p>{e(fix['summary'])}</p>
<div class="links">{before}{anchors}</div></li>
<li><strong>First release containing the commit</strong> · {_release(root, first)}
<p>The cited lines match the change. We checked all {len(rows)} public stable GitHub releases
through {tag}. The {len(rows)-1} earlier {"release lacks" if len(rows)==2 else "releases lack"} this commit.</p>
<details><summary>Check all {len(rows)} releases in publication order</summary>
<ol class="sub">{listing}</ol></details></li>
<li><strong>Regression test</strong><p>{regression}</p></li></ol>
<p class="sub">Earlier releases may contain equivalent code.
This source check does not establish runtime behavior. The list reflects public releases and tags available at the time of the check.</p>{review}
<details><summary>Repeat the source check</summary>
<p>Inspect the original commit at the cited lines.</p><div class="links">{changes}</div><p>Save <a href="trace.json" download>trace.json</a>
in a trusted generator checkout. Use a full project clone with tags at <code>../project</code>.
The command checks local Git objects against the saved release list. To fetch fresh tags and repeat the public inventory, replace <code>--git ../project</code> with <code>--fetch</code>.</p>
<code class="command">python3 -B -S -m portal releases verify-trace --record trace.json --git ../project</code>
</details></section>"""


@shell.dressed('../', 'evidence')
def render(report):
    pair, trace = report['pair'], report['trace']
    project = pair['project']
    projects._repo(project['repo'])
    root = 'https://github.com/' + project['repo']
    trace_html, jump = '', ''
    if trace:
        require(trace['repo'] == project['repo'], 'Different project for the issue')
        trace_html = _issue(root, trace)
        jump = ('<div class="jump"><a href="#issue">Issue and fix</a>'
                '<a href="#tests">Archived test comparison</a></div>')
    demo = '<meta name="robots" content="noindex">' if pair['demo'] else ''
    label = ' · Publication rehearsal' if pair['demo'] else ''
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">{demo}
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(project['name'])} · Compare releases</title><style>{_STYLE}</style></head><body>
<header><nav><a href="index.html">← Release history</a><a href="compare.json">Comparison JSON</a></nav></header>
<main><p class="sub">{e(project['repo'])}{label}</p><h1>Compare releases</h1>{jump}
{trace_html}{_measurements(root, pair)}</main></body></html>""".encode()
