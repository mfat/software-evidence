"""Publish checked source reviews as one standalone section. Every page is rebuilt from Git.

The selection lives in data. Nothing here names a repository. A review is admitted only when its
report binds to the stored reading, its digest reproduces and its pages hold no active content.
"""
from pathlib import Path
import re

from . import core, projects, qa_check, qa_diff, qa_page, qa_protocol as protocol, qa_second
from .core import DATA, decode, encode, require, sha
from .qa_brief import brief
from .render import e

NAME = 'reviews'
PREFIX = NAME + '/'
FORMAT = 'software-evidence/qa-reviews/1'
ROOT = DATA / 'qa/product'
SLUG = r'[a-z0-9][a-z0-9.-]{0,63}'
LICENSES = ('LICENSE', 'LICENSE.md', 'LICENSE.txt', 'LICENCE', 'COPYING')
CAUTION = ('Each page records what an AI reader said about one fixed version of a project, with the lines '
           'of code it quoted. A tool confirmed that every quoted line really exists in that version. '
           'Whether a statement is right was checked only where a reviewer is named. Nothing here is a '
           'security assessment, a statement about safety or an endorsement by the project’s authors.')


def selection(root=None):
    """The reviewed choice of pages. Slugs become public paths."""
    plan = core.read((root or ROOT) / 'site.json')
    protocol.fields(plan, 'version reviews comparisons')
    require(plan['version'] == 1, 'Unknown selection version')
    seen = set()
    for row in protocol.array(plan['reviews'], 1, 50):
        require(type(row) is dict and {'slug', 'repo', 'tag', 'response'} <= row.keys()
                <= {'slug', 'repo', 'tag', 'response', 'second', 'reviews', 'latest_tag'}, 'Unexpected review fields')
        require(re.fullmatch(SLUG, row['slug']) and row['slug'] not in seen | {'compare', 'licenses'}, 'Invalid slug')
        seen.add(row['slug'])
    pairs = set()
    for row in protocol.array(plan['comparisons'], 0, 50):
        protocol.fields(row, 'slug repo old_tag tag old_response response')
        require(re.fullmatch(SLUG, row['slug']) and row['slug'] not in pairs, 'Invalid comparison slug')
        pairs.add(row['slug'])
    return plan


def _reply(name, root):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.json', name), 'Unsafe reading name')
    return protocol.load(root / name)


def _request(repo, tag, clone):
    return protocol.request(repo, tag, projects.local_tag(clone, tag))


def _licence(sources):
    for name in LICENSES:
        if name in sources:
            return sources[name][1].encode()
    return None


def _shell(title, body):
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">"""
            f'<title>{e(title)}</title><style>{qa_page.STYLE}{qa_page.REVIEW_STYLE}</style><main>{body}</main></html>')


def index(catalog):
    html = ['<header id="overview"><small class="eyebrow">Software Evidence / Source reviews</small>'
            '<h1>Source reviews</h1>'
            f'<aside>{len(catalog["reviews"])} versions reviewed · {len(catalog["comparisons"])} version comparisons'
            '</aside></header>', f'<nav><h2>Read this first</h2><p class="note">{e(CAUTION)}</p>'
            '<small><a href="catalog.json">Full data</a> · <a href="../index.html">Software evidence</a></small></nav>',
            '<h2>Reviews</h2>']
    for row in catalog['reviews']:
        who = e(row['reader'])
        if row.get('second_reader'):
            who += ' · second reader ' + e(row['second_reader'])
        judged = row['claims'] - row['unreviewed']
        total = qa_page._count(row['claims'], 'statement')
        state = (f'{judged} of {total} checked by ' + e(', '.join(row['reviewers']))
                 if row['reviewers'] else f'no reviewer has checked its {total}')
        html.append(f'<article id="{row["slug"]}"><div class="status"><small>{e(row["repo"])}</small>'
                    f'<span class="badge">{e(row["tag"])}</span></div>'
                    f'<h3><a href="{row["slug"]}/index.html">{e(row["repo"])} {e(row["tag"])}</a></h3>'
                    f'<p>Read by {who} · {state} · draws on {row["quoted_files"]} of {row["files"]} files</p>'
                    f'<small><a href="{row["slug"]}/brief.json">Short data for AI agents</a> · '
                    f'<a href="{row["slug"]}/report.json">Full data</a>')
        if row['licence']:
            html.append(f' · <a href="{row["licence"]}">Licence of the quoted source</a>')
        html.append('</small></article>')
    if catalog['comparisons']:
        html.append('<h2>Version comparisons</h2>')
    for row in catalog['comparisons']:
        html.append(f'<article id="compare-{row["slug"]}"><h3><a href="compare/{row["slug"]}/index.html">'
                    f'{e(row["repo"])} {e(row["old_tag"])} → {e(row["tag"])}</a></h3>'
                    f'<p>{row["changed"]} of {row["questions"]} questions changed</p>'
                    f'<small><a href="compare/{row["slug"]}/diff.json">Full data</a></small></article>')
    html.append('<h2 id="method">How these were made</h2><p>Each review covers one exact version of a project. '
                'A reader answered the same 15 questions and quoted lines of code. The tool compared every '
                'quote with the code of that version, ran its own searches and rebuilt these pages from the '
                'stored answers. Quoted code stays under its project’s own licence.</p>')
    return _shell('Source reviews', ''.join(html)).encode()


def assemble(clones, root=None):
    """Replay every selected reading against its clone and return the standalone files."""
    root = root or ROOT
    plan = selection(root)
    files, reviews, comparisons = {}, [], []
    for row in plan['reviews']:
        clone = Path(clones[row['repo']])
        req = _request(row['repo'], row['tag'], clone)
        context, sources = {}, {}
        report = qa_check.check(req, _reply(row['response'], root), clone, page_context=context, sources=sources)
        for name in row.get('reviews', ()):
            qa_check.adjudicate(report, _reply(name, root))
        if 'latest_tag' in row:
            report['comparison'] = dict(tag=row['latest_tag'], commit=projects.local_tag(clone, row['latest_tag']))
        if 'second' in row:
            qa_second.attach(report, qa_check.check(req, _reply(row['second'], root), clone))
        require(not report['counts']['rejected'] and not report.get('judgments', {}).get('incorrect'),
                'A selected review has rejected or incorrect claims')
        slug = row['slug']
        files[f'{slug}/report.json'] = encode(report)
        files[f'{slug}/brief.json'] = encode(brief(report))
        files[f'{slug}/index.html'] = qa_page.render(report, context, home='../index.html').encode()
        licence = _licence(sources)
        if licence:
            files[f'licenses/{slug}.txt'] = licence
        reviews.append(_entry(row, report, licence))
    for row in plan['comparisons']:
        clone = Path(clones[row['repo']])
        before, after, was, now = {}, {}, {}, {}
        old = qa_check.check(_request(row['repo'], row['old_tag'], clone), _reply(row['old_response'], root),
                             clone, sources=before, sites=was)
        new = qa_check.check(_request(row['repo'], row['tag'], clone), _reply(row['response'], root),
                             clone, sources=after, sites=now)
        require(not old['counts']['rejected'] and not new['counts']['rejected'], 'Rejected claims in a comparison')
        diff = qa_diff.compare(old, new, before, after, was, now)
        slug = row['slug']
        files[f'compare/{slug}/diff.json'] = encode(diff)
        files[f'compare/{slug}/index.html'] = qa_diff.render(diff, home='../../index.html').encode()
        comparisons.append(_pair(row, diff))
    catalog = dict(schema=FORMAT, reviews=reviews, comparisons=comparisons)
    files['catalog.json'] = encode(catalog)
    files['index.html'] = index(catalog)
    files['SHA256SUMS'] = core.inventory(files)
    return files


def _entry(row, report, licence):
    claims = [c for a in report['answers'] for c in a['claims']]
    second = report.get('second')
    names = [r['reviewer'] + (f' ({r["kind"]})' if 'kind' in r else '') for r in report.get('reviewers', ())
             ] or sorted({c['reviewer'] for c in claims if 'reviewer' in c})
    return dict(slug=row['slug'], repo=row['repo'], tag=row['tag'], commit=report['request']['commit'],
                request_sha256=report['request']['request_sha256'], response_sha256=report['response_sha256'],
                reader=' '.join(report['agent'].values()),
                second_reader=' '.join(second['agent'].values()) if second else None,
                reviewers=names, claims=len(claims),
                unreviewed=sum(c['meaning'] == 'unreviewed' for c in claims), files=report['files'],
                quoted_files=len({r['path'] for c in claims for r in c['citations']}),
                licence=f'licenses/{row["slug"]}.txt' if licence else None)


def _pair(row, diff):
    return dict(slug=row['slug'], repo=row['repo'], old_tag=row['old_tag'], tag=row['tag'],
                old_commit=diff['old']['commit'], commit=diff['new']['commit'],
                questions=len(diff['questions']),
                changed=sum(q['change'] != 'unchanged' for q in diff['questions']))


def publish(files, site, root=None):
    """Admit a complete review section whose records bind to the stored readings."""
    root = root or ROOT
    require(site.get('SHA256SUMS') == core.inventory(site), 'Changed review inventory')
    catalog = decode(site['catalog.json'])
    plan = selection(root)
    require(catalog.get('schema') == FORMAT and [r['slug'] for r in catalog['reviews']] ==
            [r['slug'] for r in plan['reviews']] and [r['slug'] for r in catalog['comparisons']] ==
            [r['slug'] for r in plan['comparisons']], 'Review section differs from the selection')
    expected = {'catalog.json', 'index.html', 'SHA256SUMS'}
    for row, entry in zip(plan['reviews'], catalog['reviews'], strict=True):
        slug = row['slug']
        report = decode(site[f'{slug}/report.json'])
        reply = _reply(row['response'], root)
        require(report['response_sha256'] == sha(encode(reply)) and report['request']['repo'] == row['repo']
                and report['request']['tag'] == row['tag']
                and report['request']['request_sha256'] == reply['request_sha256'],
                'Published review differs from the stored reading')
        require(not report['counts']['rejected'], 'Rejected claims in a published review')
        require(site[f'{slug}/brief.json'] == encode(brief(report)), 'Short JSON differs from its report')
        licence = site.get(f'licenses/{slug}.txt')
        require(entry == _entry(row, report, licence), 'Catalog differs from a report')
        expected |= {f'{slug}/report.json', f'{slug}/brief.json', f'{slug}/index.html'}
        if licence is not None:
            expected.add(f'licenses/{slug}.txt')
    for row, entry in zip(plan['comparisons'], catalog['comparisons'], strict=True):
        slug = row['slug']
        diff = decode(site[f'compare/{slug}/diff.json'])
        require(entry == _pair(row, diff) and diff['repo'] == row['repo']
                and diff['old']['response_sha256'] == sha(encode(_reply(row['old_response'], root)))
                and diff['new']['response_sha256'] == sha(encode(_reply(row['response'], root))),
                'Published comparison differs from the stored readings')
        require(site[f'compare/{slug}/index.html'] == qa_diff.render(diff, home='../../index.html').encode(),
                'Comparison page differs from its record')
        expected |= {f'compare/{slug}/diff.json', f'compare/{slug}/index.html'}
    require(site.keys() == expected, 'Unexpected or missing review files')
    require(site['index.html'] == index(catalog), 'Review index differs from its catalog')
    for name, raw in site.items():
        if name.endswith('.html'):
            low = raw.lower()
            require(b'<script' not in low and b'<iframe' not in low and b'<form' not in low, 'Active content')
    files.update({PREFIX + name: raw for name, raw in site.items()})
    return dict(path=PREFIX + 'catalog.json', sha256=sha(site['catalog.json']), page=PREFIX + 'index.html',
                manifest_sha256=sha(site['SHA256SUMS']), order=[r['slug'] for r in catalog['reviews']])
