"""Publish checked source reviews as one standalone section. Every page is rebuilt from Git.

The selection lives in data. Nothing here names a repository. A review is admitted only when its
report binds to the stored reading, its digest reproduces and its pages hold no active content.
"""
from pathlib import Path
import re

from . import core, projects, qa_check, qa_diff, qa_page, qa_protocol as protocol, qa_second, runtime as live, shell
from .core import DATA, decode, encode, require, sha
from .qa_brief import brief
from .render import e

NAME = 'reviews'
PREFIX = NAME + '/'
FORMAT = 'software-evidence/qa-reviews/1'
ROOT = DATA / 'qa/product'
SLUG = r'[a-z0-9][a-z0-9.-]{0,63}'
LICENSES = ('LICENSE', 'LICENSE.md', 'LICENSE.txt', 'LICENCE', 'COPYING')
CAUTION = ('Each page records what an AI scanner said about one fixed version of a project, with the lines '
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
                <= {'slug', 'repo', 'tag', 'response', 'second', 'reviews', 'latest_tag', 'launch'}, 'Unexpected review fields')
        # The publisher's own start command for the launch runtime scanner, instead of the detected one.
        require('launch' not in row or (type(row['launch']) is list and 0 < len(row['launch']) <= 20 and all(
            isinstance(x, str) and x and x.isprintable() and len(x) <= 300 for x in row['launch'])), 'launch is a command as a list of texts')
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
    # The section is always published one level below the combined site.
    return shell.page(title, body, home='../', active='reviews', css=qa_page.REVIEW_STYLE)


def _static(row):
    """One line saying which static scanners ran and which were off."""
    listed = row.get('static_scanners')
    if not listed:
        return 'Static scanners: not recorded.'
    ran = [r['name'] for r in listed if r['enabled'] and r['files']]
    idle = [r['name'] for r in listed if r['enabled'] and not r['files']]
    off = [r['name'] for r in listed if not r['enabled']]
    parts = ['Static scanners that ran: ' + (', '.join(e(n) for n in ran) if ran else 'none')]
    if idle:
        parts.append('on with nothing to read: ' + ', '.join(e(n) for n in idle))
    if off:
        parts.append('<b>switched off: ' + ', '.join(e(n) for n in off) + '</b>')
    return ' · '.join(parts) + '.'


def _runtime(row):
    """One line saying whether the program was run for this review."""
    listed = row.get('runtime_scanners')
    if not listed:
        return 'Runtime scanners: not run. Everything here comes from reading the code.'
    words = {'ran': 'ran', 'off': 'switched off', 'nothing_to_run': 'on with nothing to run'}
    return 'Runtime scanners: ' + ' · '.join(f'{e(r["name"])} {words.get(r["state"], "unknown")}' for r in listed) + '.'


def index(catalog):
    html = ['<p class="crumb"><a href="../index.html">Software evidence</a> / Source reviews</p>'
            f'<header class="card head" id="overview"><div class="row nw">{shell.tile("file-check")}<div>'
            '<h1>Source reviews</h1>'
            f'<p class="small mute">{len(catalog["reviews"])} versions reviewed · '
            f'{len(catalog["comparisons"])} version comparisons</p></div></div>'
            f'<div class="row acts"><a class="btn ai" href="../{shell.AGENTS_PAGE}">{shell.icon("bot")}Ask your AI agent</a>'
            f'<a class="btn primary" href="catalog.json">{shell.icon("download")}Full data</a></div>'
            f'<div class="alert"><strong>Read this first.</strong> {e(CAUTION)}</div></header>',
            '<section class="sec"><h2>Reviews</h2><p class="help">One card per reviewed version. Each says who read '
            'the code, how many statements a reviewer has checked and how much of the code the statements draw on.</p>']
    for row in catalog['reviews']:
        def label(name, kind):
            return qa_page.source(dict(zip(('name', 'version'), name.rsplit(' ', 1)), kind=kind))
        who = label(row['reader'], row.get('reader_kind', 'model'))
        for n, other in enumerate(row.get('other_readers', ()), 2):
            who += (' · second ' if n == 2 else f' · number {n} ') + label(other['name'], other['kind'])
        judged = row['claims'] - row['unreviewed']
        total = qa_page._count(row['claims'], 'statement')
        state = (f'{judged} of {total} checked by ' + e(', '.join(
            ('AI reviewer ' if name.endswith('(model)') else '') + name for name in row['reviewers']))
                 if row['reviewers'] else f'no reviewer has checked its {total}')
        share = 100 * judged / row['claims'] if row['claims'] else 0
        html.append(f'<article id="{row["slug"]}"><div class="status"><small>{e(row["repo"])}</small>'
                    f'<span class="badge quiet">{e(row["tag"])}</span></div>'
                    f'<h3><a href="{row["slug"]}/index.html">{e(row["repo"])} {e(row["tag"])}</a></h3>'
                    f'<p>Read by {who} · {state} · draws on {row["quoted_files"]} of {row["files"]} files</p>'
                    f'<div style="max-width:420px;margin:10px 0">{shell.meter(share, "ok" if judged else "warn")}</div>'
                    f'<p class="small mute">{_static(row)}<br>{_runtime(row)}</p>'
                    f'<small><a href="{row["slug"]}/brief.json">Short data for AI agents</a> · '
                    f'<a href="{row["slug"]}/report.json">Full data</a>')
        if row['licence']:
            html.append(f' · <a href="{row["licence"]}">Licence of the quoted source</a>')
        html.append('</small></article>')
    html.append('</section>')
    if catalog['comparisons']:
        html.append('<section class="sec"><h2>Version comparisons</h2><p class="help">What changed between two '
                    'reviewed versions of the same project.</p>')
    for row in catalog['comparisons']:
        html.append(f'<article id="compare-{row["slug"]}"><h3><a href="compare/{row["slug"]}/index.html">'
                    f'{e(row["repo"])} {e(row["old_tag"])} → {e(row["tag"])}</a></h3>'
                    f'<p>{row["changed"]} of {row["questions"]} questions changed</p>'
                    f'<small><a href="compare/{row["slug"]}/diff.json">Full data</a></small></article>')
    if catalog['comparisons']:
        html.append('</section>')
    html.append('<section class="sec method"><h2 id="method">How these were made</h2><p>Each review covers one exact version of a project. '
                'An AI scanner answered the same 15 questions and quoted lines of code. The tool compared every '
                'quote with the code of that version, ran its own searches and rebuilt these pages from the '
                'stored answers. Where a review says runtime scanners ran, the program was also run in a '
                'locked-down container with the internet cut off, and what it tried to do is listed on its page. Quoted code stays under its project’s own licence.</p></section>')
    return _shell('Source reviews', ''.join(html)).encode()


def assemble(clones, root=None, runtime=None):
    """Replay every selected reading against its clone and return the standalone files.

    ``runtime`` maps a slug to a runtime report made elsewhere. It is untrusted: one that is malformed
    or observed another version is left out, and the page then says the program was not run.
    """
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
        # One name or a list of names: further AI scanners or people on the same request.
        more = row.get('second', [])
        for name in [more] if isinstance(more, str) else more:
            qa_second.attach(report, qa_check.check(req, _reply(name, root), clone))
        require(not report['counts']['rejected'] and not report.get('judgments', {}).get('incorrect'),
                'A selected review has rejected or incorrect claims')
        slug = row['slug']
        observed = (runtime or {}).get(slug)
        if observed is not None:
            try:
                report['runtime'] = live.bind(observed, req)
            except (ValueError, KeyError, TypeError):
                pass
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
                reader=qa_page.who(report['agent']), reader_kind=report['agent'].get('kind', 'model'),
                second_reader=qa_page.who(second['agent']) if second else None,
                other_readers=[dict(name=qa_page.who(o['agent']), kind=o['agent'].get('kind', 'model'))
                               for o in report.get('others', ())],
                static_scanners=[dict(name=r['name'], enabled=r['enabled'], files=r['files'], call_sites=r['call_sites'])
                                 for r in report.get('scanners', ())],
                tool=report.get('tool'), reviewers=names, claims=len(claims),
                runtime_scanners=live.brief(report['runtime']) if 'runtime' in report else None,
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
        if 'runtime' in report:
            live.bind(report['runtime'], report['request'])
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
