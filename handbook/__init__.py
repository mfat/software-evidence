"""Render the public guide using only reviewed, local files and the standard library."""
from portal import shell
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from portal.render import icon

HERE = Path(__file__).parent
REPO = 'https://github.com/mfat/software-evidence'
LIVE = 'https://mfat.github.io/software-evidence/'
SECTIONS = {
    'Get started': [
        ('', 'Overview', 'layers'),
        ('start', 'Quick start', 'terminal'),
        ('reports', 'Read a report', 'file'),
        ('limits', 'What the results mean', 'info'),
    ],
    'Tutorials': [
        ('verify', 'Verify an answer', 'retry'),
        ('behavior', 'Test a function', 'test'),
        ('agents', 'Work with an agent', 'dots'),
        ('publish', 'Publish and restore', 'branch'),
    ],
    'Reference': [
        ('cli', 'CLI reference', 'code'),
        ('troubleshooting', 'Troubleshooting', 'settings'),
        ('resources', 'Further reading', 'repo'),
    ],
}
PAGES = {slug: (title, group, symbol) for group, pages in SECTIONS.items()
         for slug, title, symbol in pages}
ROUTES = {slug: (slug + '/' if slug else '') + 'index.html' for slug in PAGES}


class Sections(HTMLParser):
    """Index each section once. Search never needs to fetch or parse other pages."""
    def __init__(self, body):
        super().__init__()
        self.rows = [['', '', '']]
        self.heading = False
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == 'h2':
            self.rows.append([dict(attrs)['id'], '', ''])
            self.heading = True

    def handle_endtag(self, tag):
        if tag == 'h2':
            self.heading = False

    def handle_data(self, data):
        self.rows[-1][1 if self.heading else 2] += data + ' '


def sidebar(current, base):
    parts = []
    for group, pages in SECTIONS.items():
        parts.append(f'<h2>{group}</h2>')
        for slug, title, symbol in pages:
            state = ' aria-current="page"' if current == slug else ''
            parts.append(f'<a href="{base}{ROUTES[slug]}"{state}>{icon(symbol)}{title}</a>')
    return ''.join(parts)


def home():
    cards = []
    for slug, description in [
        ('reports', 'See how two stream URLs produce different paths in TVHplayer.'),
        ('verify', 'Check a published answer against the same code on your machine.'),
        ('publish', 'Put your own reports on GitHub Pages and keep a verified backup.'),
    ]:
        title, _, symbol = PAGES[slug]
        cards.append(f'<a class="card" href="{ROUTES[slug]}"><span>{icon(symbol)}</span>'
                     f'<strong>{title} {icon("arrow")}</strong><p>{description}</p></a>')
    return f'''<div class="hero">
<div><div class="eyebrow">Documentation</div>
<h1>Software evidence</h1>
<p>Trace a claim about a release back to the code. Read the source, inspect test results and repeat the checks yourself.</p>
<div class="actions"><a href="{ROUTES['start']}">Quick start {icon('arrow')}</a>
<a href="{ROUTES['cli']}">{icon('terminal')} CLI reference</a></div></div>
<img alt="" src="layers.svg" width="360" height="280"></div>
<h2 id="guides">Choose a guide</h2><div class="cards">{''.join(cards)}</div>
<h2 id="examples">Explore published examples</h2>
<div class="examples">
<a href="{LIVE}projects/sshpilot/path.html"><span>SSH Pilot</span>Where does a download destination go? {icon('ext')}</a>
<a href="{LIVE}projects/tvhplayer/behavior.html"><span>TVHplayer</span>Which inputs did the tests cover? {icon('ext')}</a>
<a href="{LIVE}onboarding/"><span>pip and Redis</span>How do Python and C reports differ? {icon('ext')}</a>
</div>'''


def page(slug, body, sections):
    title, group, _ = PAGES[slug]
    base = '../' if slug else ''
    toc = pager = ''
    if slug:
        entries = ''.join(f'<a href="#{anchor}">{escape(label.strip())}</a>'
                          for anchor, label, _ in sections if anchor)
        toc = f'<nav class="toc" aria-label="On this page"><h2>On this page</h2>{entries}</nav>'
        keys = list(PAGES)
        i = keys.index(slug)
        body = f'<div class="eyebrow">{group}</div><h1>{title}</h1>' + body
        for k, name in [(i - 1, 'Previous'), (i + 1, 'Next')]:
            if k < len(keys):
                dest = keys[k]
                pager += (f'<a href="{base}{ROUTES[dest]}"><small>{name}</small>'
                          f'{PAGES[dest][0]}</a>')
        pager = f'<nav class="pager" aria-label="More guides">{pager}</nav>'
    return f'''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'">
<title>{title} · Software evidence docs</title>
<link rel="stylesheet" href="{base}guide.css">
<script defer src="{base}guide.js"></script>
</head><body data-base="{base}">
<a class="skip" href="#content">Skip to content</a>
<header><div class="top">
<a class="brand" href="{base}index.html"><span>{icon('layers')}</span>Software evidence</a>
<a class="reports" href="{LIVE}projects/">Reports {icon('ext')}</a>
<a class="github" href="{REPO}">GitHub {icon('ext')}</a>
<button class="search" aria-label="Search docs" hidden>{icon('search')}<span>Search docs</span><kbd>/</kbd></button>
</div></header>
<div class="layout">
<nav aria-label="Documentation" class="rail"><details open><summary>{icon('menu')} Browse docs</summary>
<div>{sidebar(slug, base)}</div></details></nav>
<main id="content" class="{'reading' if slug else 'home'}">
<article>{body}{pager}</article>{toc}
<footer><a href="{base}../index.html">{icon('layers')} Evidence viewer</a><a href="{REPO}/blob/main/ROADMAP.md">Public preview {icon('ext')}</a></footer>
</main></div>
<dialog aria-label="Search documentation"><div class="query">{icon('search')}
<input type="search" aria-label="Search docs" autocomplete="off" placeholder="Search guides and commands" autofocus>
<button aria-label="Close search">Esc</button></div>
<div id="count" role="status"></div><div id="search-results"></div></dialog>
</body></html>'''.encode()


def render():
    files, index = {}, []
    for slug, path in ROUTES.items():
        body = (HERE / (slug + '.html')).read_text(encoding='utf-8') if slug else home()
        # Keep walkthroughs usable in a minimal local build without hosted reports.
        body = body.replace('href="../../', 'href="' + LIVE)
        body = re.sub(r'href="(\.\./[a-z-]+/)(?=["#])', r'href="\1index.html', body)
        sections = Sections(body).rows
        for anchor, label, text in sections:
            index.append([path + ('#' + anchor if anchor else ''), PAGES[slug][0],
                          label.strip(), ' '.join(text.split())])
        depth = path.count('/') + 1
        files['guide/' + path] = shell.wrap(page(slug, body, sections), '../' * depth, 'docs', linked=True)
    files['guide/guide.css'] = shell.sheet((HERE / 'guide.css').read_bytes())
    files['guide/layers.svg'] = (HERE / 'layers.svg').read_bytes()
    script = (HERE / 'guide.js').read_text(encoding='utf-8')
    files['guide/guide.js'] = ('const sections = ' + json.dumps(index) + ';\n' + script).encode()
    return files
