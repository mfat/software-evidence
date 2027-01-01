"""One look for every page: colours for light and dark, the top bar, the footer and small charts.

New pages are built with ``page``. Pages from older generators keep their layout and pass through
``wrap``, which maps their fixed colours to the shared palette and adds the same bar and footer.
Icons are the Lucide set (ISC licence, see licenses/lucide.txt).
"""
import colorsys
import functools
import hashlib
import json
import re
from base64 import b64encode
from html import escape as e
from pathlib import Path

HERE = Path(__file__).parent
_ICONS = json.loads((HERE / 'lucide.json').read_text(encoding='utf-8'))
MARK = 'class="se-bar"'


def site():
    """Name, repository and public address of this publication. They live in data, not in code."""
    path = HERE.parent / 'data' / 'site.json'
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    return dict(name='Software Evidence', repository=None, address=None)


def icon(name, size=18, cls=''):
    return (f'<svg class="se-i{" " + cls if cls else ""}" aria-hidden="true" width="{size}" height="{size}" '
            'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            f'stroke-linejoin="round">{_ICONS[name]}</svg>')


LIGHT = dict(bg='#f5f7fb', surface='#ffffff', soft='#f1f4f9', fill='#e6ebf3', ink='#0f172a', muted='#475569',
             faint='#64748b', line='#e2e8f0', strong='#b6c2d4', accent='#1d4ed8', accentsoft='#e8efff',
             on='#ffffff', green='#15703a', greensoft='#e3f6ea', greenline='#a9dfbd', amber='#92400e',
             ambersoft='#fdf0d9', amberline='#f1cf94', ambermid='#d97706', vio='#6d28d9', viosoft='#f0e9ff',
             teal='#0f766e', tealsoft='#dff5f1', rose='#be123c', rosesoft='#ffe6ec', code='#0f172a',
             codeink='#e2e8f0', shadow='#0f172a14')
DARK = dict(bg='#0a1120', surface='#111a2c', soft='#16213a', fill='#1e2a45', ink='#e8edf6', muted='#a3b0c5',
            faint='#8593ab', line='#25314a', strong='#3b4a69', accent='#8fb4ff', accentsoft='#16264a',
            on='#0a1120', green='#7fe0a2', greensoft='#10301f', greenline='#1f5a3a', amber='#f5c26b',
            ambersoft='#3a2a0e', amberline='#6b4d16', ambermid='#f5c26b', vio='#c4a8ff', viosoft='#2a1f4d',
            teal='#6ee7d8', tealsoft='#0e322f', rose='#ff9db3', rosesoft='#431524', code='#060b16',
            codeink='#dbe4f3', shadow='#00000055')


def _vars(values):
    return ';'.join(f'--se-{k}:{v}' for k, v in values.items())


TOKENS = (':root{color-scheme:light dark;' + _vars(LIGHT) + '}'
          '@media(prefers-color-scheme:dark){:root{' + _vars(DARK) + '}}')

FONT = 'Inter,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif'
MONO = '"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace'

# The bar and footer use their own class names and set every property they rely on, so the
# element rules of older pages (header, nav, a, svg) cannot reach them.
BAR = f"""
.se-bar,.se-foot{{all:revert;display:block;box-sizing:border-box;width:100%;grid-column:1/-1;flex:0 0 100%;
margin:0;background:var(--se-surface);color:var(--se-ink);font:500 15px/1.4 {FONT};letter-spacing:0;
text-align:left;position:relative;z-index:30}}
.se-bar{{border-bottom:1px solid var(--se-line)}}.se-foot{{border-top:1px solid var(--se-line);margin-top:48px;
font-size:14px;color:var(--se-muted)}}
.se-bar *,.se-foot *{{box-sizing:border-box}}
.se-in{{max-width:1180px;margin:0 auto;padding:10px 24px;display:flex;flex-wrap:wrap;align-items:center;gap:8px 24px}}
.se-foot .se-in{{padding:18px 24px;justify-content:space-between}}
.se-bar a,.se-foot a{{color:var(--se-muted);text-decoration:none;font-weight:500;font-size:inherit;border:0;
background:none;padding:0;margin:0;display:inline-flex;align-items:center;gap:8px;min-height:44px;
outline-offset:2px;border-radius:6px;width:auto;box-shadow:none}}
.se-bar a:hover,.se-foot a:hover{{color:var(--se-ink);text-decoration:underline;background:none}}
.se-bar a:focus-visible,.se-foot a:focus-visible{{outline:2px solid var(--se-accent)}}
.se-bar svg,.se-foot svg{{width:18px;height:18px;flex:none;fill:none;stroke:currentColor;margin:0;display:block}}
.se-bar .se-brand{{color:var(--se-ink);font-weight:700;font-size:17px;gap:10px;display:inline-flex;align-items:center;min-height:44px}}
.se-bar a.se-brand:hover{{text-decoration:none}}
.se-logo{{display:inline-flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:9px;
background:var(--se-accent);color:var(--se-on)}}.se-bar .se-logo svg{{width:20px;height:20px}}
.se-links{{display:flex;flex-wrap:wrap;gap:0 22px;flex:1 1 380px}}
.se-bar a.se-on{{color:var(--se-ink);box-shadow:inset 0 -2px 0 var(--se-accent);border-radius:0}}
.se-act{{display:flex;flex-wrap:wrap;gap:10px}}
.se-bar a.se-btn{{padding:0 14px;border-radius:8px;font-size:14px;font-weight:600;color:var(--se-ink);
border:1px solid var(--se-line)}}
.se-bar a.se-ai{{background:var(--se-viosoft);color:var(--se-vio);border-color:transparent}}
.se-foot .se-links{{flex:0 1 auto;gap:0 24px}}.se-foot a{{color:var(--se-accent)}}
@media(max-width:700px){{.se-in{{padding:8px 16px;gap:2px 16px}}.se-links{{flex-basis:100%;order:3;gap:0 18px}}
.se-bar a.se-btn span{{display:none}}.se-bar a.se-btn{{padding:0 13px}}.se-act{{margin-left:auto}}}}
@media print{{.se-bar,.se-foot{{display:none}}}}
"""

SECTIONS = (('reviews', 'Reviews'), ('evidence', 'Evidence'), ('tests', 'Test results'), ('docs', 'Docs'))
AGENTS_PAGE = 'for-ai-agents.html'
SETUP_PAGE = 'setup.html'
ICON_LICENCE = 'licenses/lucide.txt'


def bar(home=None, active=None, top='index.html', external=True):
    """``home`` is the relative path to the combined site, with a trailing slash, or None outside it."""
    info = site()
    logo = f'<span class="se-logo">{icon("shield-check", 20)}</span>{e(info["name"])}'
    links = actions = ''
    if home is not None:
        brand = f'<a class="se-brand" href="{home}index.html">{logo}</a>'
        on = ' class="se-on" aria-current="true"'
        links = '<div class="se-links">' + ''.join(
            f'<a{on if key == active else ""} href="{home}index.html#{key}">{label}</a>'
            for key, label in SECTIONS) + '</div>'
        actions = (f'<a class="se-btn se-ai{" se-cur" if active == "agents" else ""}" href="{home}{AGENTS_PAGE}">'
                   f'{icon("bot")}<span>For AI agents</span></a>')
    else:
        brand = (f'<a class="se-brand" href="{top}">{logo}</a>' if external
                 else f'<span class="se-brand">{logo}</span>')
        links = '<div class="se-links"></div>'
    if info['repository'] and external:
        actions += (f'<a class="se-btn" rel="noreferrer" href="{e(info["repository"])}">{icon("code")}'
                    '<span>GitHub</span></a>')
    return f'<div {MARK} role="navigation" aria-label="Site"><div class="se-in">{brand}{links}' \
           f'<div class="se-act">{actions}</div></div></div>'


def links(home=None, external=True, top='index.html'):
    """Every address the bar and footer add to a page, for link checks."""
    found = re.findall(r'href="([^"]+)"', bar(home, None, top, external) + foot(home, external))
    return set(found)


def foot(home=None, external=True):
    info = site()
    links = ''
    if not external:
        info = dict(info, repository=None)
    if info['repository']:
        links += f'<a rel="noreferrer" href="{e(info["repository"])}">Source code</a>'
    if home is not None:
        links += (f'<a href="{home}index.html#docs">Documentation</a><a href="{home}{AGENTS_PAGE}">For AI agents</a>'
                  f'<a href="{home}{ICON_LICENCE}">Icon licence</a>')
    if info['repository']:
        links += f'<a rel="noreferrer" href="{e(info["repository"])}/issues">Report an error</a>'
    return (f'<div class="se-foot"><div class="se-in"><span>{e(info["name"])} · open source under the MIT licence'
            f'</span><div class="se-links">{links}</div></div></div>')


# ---- recolouring older pages ----------------------------------------------------------------

_HEX = re.compile(r'#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-fA-F])|(?<![-\w])(white)(?![-\w])')
_RULE = re.compile(r'([^{}]*)\{([^{}]*)\}')
_GOOD = re.compile(r'pass|\bok\b|good|match|success|verified|supported|confirmed|\bdone\b', re.I)


def _shade(value):
    if value == 'white':
        return 1.0, 0.0, 0.0
    if len(value) == 3:
        value = ''.join(c * 2 for c in value)
    r, g, b = (int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, _ = colorsys.rgb_to_hls(r, g, b)
    return l, max(r, g, b) - min(r, g, b), h * 360


def _family(chroma, hue, limit):
    if chroma < limit:
        return 'n'
    if hue < 75 or hue >= 330:
        return 'warm'
    if hue < 200:
        return 'green'
    return 'blue' if hue < 262 else 'vio'


def _text(l, chroma, hue, under, good):
    if l >= 0.72:
        return 'codeink' if under == 'code' else 'on' if under in ('accent', 'amber', 'green') else 'faint'
    fam = _family(chroma, hue, 0.16)
    if l < 0.22 and chroma < 0.3 or fam == 'n' and l < 0.27:
        return 'ink'
    if fam == 'n':
        return 'muted' if l < 0.45 else 'faint'
    return {'warm': 'amber', 'green': 'green' if good else 'accent', 'blue': 'accent', 'vio': 'vio'}[fam]


def _back(l, chroma, hue, good):
    if l >= 0.9:
        fam = _family(chroma, hue, 0.045)
        if fam == 'n':
            return 'surface' if l >= 0.985 else 'soft'
        return {'warm': 'ambersoft', 'green': 'greensoft' if good else 'accentsoft', 'blue': 'accentsoft',
                'vio': 'viosoft'}[fam]
    fam = _family(chroma, hue, 0.12)
    if l >= 0.7:
        return {'n': 'fill', 'warm': 'amberline', 'green': 'greenline' if good else 'fill', 'blue': 'fill',
                'vio': 'viosoft'}[fam]
    if l >= 0.45:
        return {'n': 'strong', 'warm': 'ambermid', 'green': 'green' if good else 'accent', 'blue': 'accent',
                'vio': 'vio'}[fam]
    if fam == 'n' or l < 0.2 and chroma < 0.2:
        return 'code'
    return {'warm': 'amber', 'green': 'green' if good else 'accent', 'blue': 'accent', 'vio': 'vio'}[fam]


def _edge(l, chroma, hue, good):
    if l >= 0.7:
        fam = _family(chroma, hue, 0.12)
        return {'warm': 'amberline', 'green': 'greenline' if good else 'line'}.get(fam, 'line')
    if l >= 0.45:
        fam = _family(chroma, hue, 0.16)
        return {'n': 'strong', 'warm': 'ambermid'}.get(fam, 'green' if good and fam == 'green' else 'accent')
    return _text(l, chroma, hue, None, good)


def _kind(prop):
    if prop.startswith('--'):
        return 'var'
    if prop.startswith('background'):
        return 'back'
    if prop in ('color', 'fill', 'stroke', 'caret-color', '-webkit-text-fill-color', 'accent-color'):
        return 'text'
    return 'edge'


def _declarations(selector, body):
    good = bool(_GOOD.search(selector))
    parts = body.split(';')
    under = None
    for part in parts:
        prop, _, value = part.partition(':')
        if prop.strip().lower().startswith('background'):
            m = _HEX.search(value)
            if m:
                under = _back(*_shade(m[1] or m[2]), good)
    out = []
    for part in parts:
        prop, colon, value = part.partition(':')
        kind = _kind(prop.strip().lower())

        def swap(m, kind=kind):
            shade = _shade(m[1] or m[2])
            use = kind
            if kind == 'var':
                use = 'text' if shade[0] < 0.5 else 'back' if shade[0] >= 0.9 else 'edge'
            name = (_text(*shade, under, good) if use == 'text' else _back(*shade, good) if use == 'back'
                    else _edge(*shade, good))
            return f'var(--se-{name})'
        out.append(prop + colon + _HEX.sub(swap, value) if colon else part)
    return ';'.join(out)


def recolor_css(css):
    return _RULE.sub(lambda m: m[1] + '{' + _declarations(m[1], m[2]) + '}', css)


def recolor(page):
    """Map fixed colours in style sheets and style attributes. Scripts stay byte-identical for their hashes."""
    parts = re.split(r'(<script\b.*?</script>)', page, flags=re.S)
    for i in range(0, len(parts), 2):
        part = re.sub(r'(<style[^>]*>)(.*?)(</style>)', lambda m: m[1] + recolor_css(m[2]) + m[3], parts[i], flags=re.S)
        parts[i] = re.sub(r'(\sstyle=")([^"]*)(")', lambda m: m[1] + _declarations('', m[2]) + m[3], part)
    return ''.join(parts)


_POLICY = re.compile(r"style-src((?: 'sha256-[A-Za-z0-9+/=]+')+)")


def wrap(raw, home=None, active=None, extra='', linked=False, top='index.html', external=True):
    """Dress a page from an older generator. Returns the same type it was given.

    With ``linked`` the page loads its styles from a file, which ``sheet`` prepares instead.
    A page that allows its style sheet by hash keeps one sheet and gets the new hash.
    Without ``external`` the bar and footer link nowhere outside the site.
    """
    text = raw.decode() if isinstance(raw, bytes) else raw
    if MARK in text:
        return raw
    if text.count('</head>') != 1 or not re.search(r'<body[^>]*>', text) or text.count('</body>') != 1:
        raise ValueError('Expected one head and one body in a generated page')
    added = TOKENS + BAR + LEGACY + extra
    head = '<meta name="color-scheme" content="light dark">'
    pinned = _POLICY.search(text)
    if pinned:
        if text.count('<style>') != 1 or pinned[1].count('sha256-') != 1:
            raise ValueError('Expected one hashed style sheet')
        start = text.index('<style>') + 7
        end = text.index('</style>', start)
        css = recolor_css(text[start:end]) + added
        digest = b64encode(hashlib.sha256(css.encode()).digest()).decode()
        text = text[:start] + css + text[end:]
        text = _POLICY.sub(f"style-src 'sha256-{digest}'", text, count=1)
    elif not linked:
        text = recolor(text)
        head += f'<style>{added}</style>'
    text = text.replace('</head>', head + '</head>')
    text = re.sub(r'<body[^>]*>', lambda m: m[0] + bar(home, active, top, external), text, count=1)
    text = text.replace('</body>', foot(home, external) + '</body>')
    return text.encode() if isinstance(raw, bytes) else text


def sheet(raw, extra=''):
    """The same treatment for a separate style sheet file."""
    text = raw.decode() if isinstance(raw, bytes) else raw
    text = recolor_css(text) + TOKENS + BAR + LEGACY + extra
    return text.encode() if isinstance(raw, bytes) else text


def dressed(home=None, active=None, extra='', external=True):
    """Decorate a render function. ``home`` and ``external`` may be functions of its arguments."""
    def decorate(render):
        @functools.wraps(render)
        def inner(*args, **kwargs):
            where = home(*args, **kwargs) if callable(home) else home
            out = external(*args, **kwargs) if callable(external) else external
            return wrap(render(*args, **kwargs), where, active, extra, external=out)
        return inner
    return decorate


LEGACY = f"""
html{{background:var(--se-bg)}}body{{font-family:{FONT}}}
code,pre,kbd,samp{{font-family:{MONO}}}
::selection{{background:var(--se-accentsoft)}}
"""

# ---- new pages ------------------------------------------------------------------------------

STYLE = f"""
*{{box-sizing:border-box}}html{{background:var(--se-bg);-webkit-text-size-adjust:100%}}
body{{margin:0;color:var(--se-ink);font:16px/1.55 {FONT};overflow-wrap:anywhere}}
a{{color:var(--se-accent);text-decoration:none}}a:hover{{text-decoration:underline}}
:focus-visible{{outline:2px solid var(--se-accent);outline-offset:2px;border-radius:4px}}
main{{max-width:1180px;margin:0 auto;padding:24px 24px 16px}}
h1,h2,h3,p{{margin:0}}h1{{font-size:clamp(1.7rem,4.2vw,2.6rem);line-height:1.12;letter-spacing:-.02em}}
h2{{font-size:1.45rem;letter-spacing:-.01em;margin-bottom:4px}}h3{{font-size:1.06rem}}
code,pre,kbd{{font-family:{MONO};font-size:.86em}}
[id]{{scroll-margin-top:16px}}
.sec{{margin-top:40px}}.help{{color:var(--se-muted);max-width:760px;margin-bottom:18px}}
.card{{background:var(--se-surface);border:1px solid var(--se-line);border-radius:12px}}
.pad{{padding:20px}}.mute{{color:var(--se-muted)}}.small{{font-size:.875rem}}
.crumb{{font-size:.875rem;color:var(--se-muted);margin-bottom:14px}}
.grid{{display:grid;gap:16px}}.g2{{grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))}}
.g3{{grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))}}
.g4{{grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr))}}
.row{{display:flex;flex-wrap:wrap;align-items:center;gap:10px}}
.tile{{display:inline-flex;align-items:center;justify-content:center;width:44px;height:44px;border-radius:10px;
flex:none;background:var(--se-accentsoft);color:var(--se-accent)}}
.t-vio{{background:var(--se-viosoft);color:var(--se-vio)}}.t-teal{{background:var(--se-tealsoft);color:var(--se-teal)}}
.t-rose{{background:var(--se-rosesoft);color:var(--se-rose)}}.t-ok{{background:var(--se-greensoft);color:var(--se-green)}}
.t-warn{{background:var(--se-ambersoft);color:var(--se-amber)}}
.c-accent{{color:var(--se-accent)}}.c-vio{{color:var(--se-vio)}}.c-teal{{color:var(--se-teal)}}
.c-rose{{color:var(--se-rose)}}.c-ok{{color:var(--se-green)}}.c-warn{{color:var(--se-amber)}}
.chip{{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-size:.8125rem;
font-weight:600;background:var(--se-fill);color:var(--se-muted);white-space:nowrap}}
.chip.ok{{background:var(--se-greensoft);color:var(--se-green)}}
.chip.warn{{background:var(--se-ambersoft);color:var(--se-amber)}}
.chip.vio{{background:var(--se-viosoft);color:var(--se-vio)}}
a.chip:hover{{text-decoration:none;filter:brightness(.97)}}
.btn{{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 16px;border-radius:8px;
border:1px solid var(--se-line);background:var(--se-surface);color:var(--se-ink);font-weight:600;font-size:.9rem}}
.btn:hover{{text-decoration:none;border-color:var(--se-strong)}}
.btn.primary{{background:var(--se-accent);border-color:var(--se-accent);color:var(--se-on)}}
.btn.ai{{background:var(--se-viosoft);border-color:transparent;color:var(--se-vio)}}
.stat{{display:flex;align-items:center;gap:14px;padding:18px 20px}}
.stat b{{display:block;font-size:1.75rem;line-height:1.1;font-weight:700}}.stat span{{font-size:.875rem;color:var(--se-muted)}}
.ring{{flex:none}}.ring circle{{fill:none;stroke-width:3.6}}.ring .track{{stroke:var(--se-fill)}}
.meter{{height:8px;border-radius:999px;background:var(--se-fill);overflow:hidden}}
.meter i{{display:block;height:100%;border-radius:999px;background:var(--se-accent);min-width:3px}}
.meter .ok{{background:var(--se-green)}}.meter .warn{{background:var(--se-ambermid)}}
.meter .rose{{background:var(--se-rose)}}.meter .vio{{background:var(--se-vio)}}.meter .teal{{background:var(--se-teal)}}
.tbl{{width:100%;border-collapse:separate;border-spacing:0}}
.tbl th,.tbl td{{text-align:left;padding:13px 18px;border-bottom:1px solid var(--se-line);vertical-align:middle}}
.tbl thead th{{font-size:.8125rem;color:var(--se-muted);font-weight:600}}
.tbl tbody tr:last-child>*{{border-bottom:0}}.tbl .num{{text-align:right;font-variant-numeric:tabular-nums}}
.scroll{{overflow-x:auto}}.tbl th,.tbl td{{overflow-wrap:break-word}}
.codebox{{display:flex;align-items:stretch;background:var(--se-code);border-radius:10px;overflow:hidden}}
.codebox pre{{margin:0;padding:14px 16px;flex:1 1 auto;min-width:0;color:var(--se-codeink);font-size:.8125rem;
line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere;user-select:all}}
.codebox button{{flex:none;width:52px;border:0;border-left:1px solid #ffffff22;background:transparent;
color:var(--se-codeink);cursor:pointer;display:inline-flex;align-items:center;justify-content:center}}
.codebox button:hover{{background:#ffffff14}}.codebox .yes,.codebox .done .no{{display:none}}
.codebox .done .yes{{display:block}}
.alert{{display:flex;gap:10px;padding:12px 16px;border-radius:10px;background:var(--se-ambersoft);color:var(--se-amber);
font-size:.9rem}}.alert a{{color:inherit;text-decoration:underline}}.alert svg{{flex:none;margin-top:2px}}
.nw{{flex-wrap:nowrap}}.nw>div{{min-width:0}}
.eyebrow{{font-size:.75rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase}}
svg.se-i{{flex:none;vertical-align:-3px}}
@media(max-width:700px){{main{{padding:16px 16px 8px}}.sec{{margin-top:32px}}.tbl th,.tbl td{{padding:11px 12px}}
.tbl.stack thead{{display:none}}.tbl.stack,.tbl.stack tbody{{display:block}}.tbl.stack tr{{display:block;padding:12px 14px;border-bottom:1px solid var(--se-line)}}
.tbl.stack tr:last-child{{border-bottom:0}}.tbl.stack th,.tbl.stack td{{display:block;padding:3px 0;border:0;text-align:left}}
.tbl.stack td[data-l]::before{{content:attr(data-l) " · ";color:var(--se-muted);font-size:.8125rem}}
.tbl.stack td:empty{{display:none}}}}
@media print{{html{{background:#fff}}.card{{break-inside:avoid}}}}
"""

COPY_JS = ("document.addEventListener('click',function(e){var b=e.target.closest('[data-copy]');if(!b)return;"
           "navigator.clipboard.writeText(b.parentElement.querySelector('pre').textContent).then(function(){"
           "b.classList.add('done');setTimeout(function(){b.classList.remove('done')},1600)})})")


def page(title, body, home=None, active=None, css='', script=None):
    """A complete page in the shared design. ``script`` is inline and allowed by its hash only."""
    policy = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    tail = ''
    if script:
        digest = b64encode(hashlib.sha256(script.encode()).digest()).decode()
        policy = policy.replace("style-src", f"script-src 'sha256-{digest}'; style-src")
        tail = f'<script>{script}</script>'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="referrer" content="no-referrer"><meta name="color-scheme" content="light dark">'
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
            f'<title>{e(title)}</title><style>{TOKENS}{BAR}{STYLE}{css}</style></head><body>'
            f'{bar(home, active)}<main>{body}</main>{foot(home)}{tail}</body></html>')


def ring(percent, tone='accent', label='', size=64):
    percent = max(0, min(100, round(percent)))
    return (f'<svg class="ring" role="img" aria-label="{e(label)}" width="{size}" height="{size}" viewBox="0 0 36 36">'
            '<circle class="track" cx="18" cy="18" r="15.9"/>'
            f'<circle cx="18" cy="18" r="15.9" style="stroke:var(--se-{tone})" stroke-linecap="round" '
            f'stroke-dasharray="{percent} 100" transform="rotate(-90 18 18)"/></svg>')


def meter(percent, tone=''):
    percent = max(0, min(100, percent))
    cls = f' class="{tone}"' if tone else ''
    return f'<div class="meter"><i{cls} style="width:{percent:.4g}%"></i></div>'


def tile(name, tone=''):
    return f'<span class="tile{" t-" + tone if tone else ""}">{icon(name, 22)}</span>'


def chip(text, tone='', name=None, href=None):
    if name is None:
        name = {'ok': 'circle-check', 'warn': 'triangle-alert'}.get(tone)
    mark = icon(name, 14) if name else ''
    cls = f'chip{" " + tone if tone else ""}'
    if href:
        return f'<a class="{cls}" href="{href}">{mark}{text}</a>'
    return f'<span class="{cls}">{mark}{text}</span>'


def codebox(text, label='Copy'):
    return (f'<div class="codebox"><pre>{e(text)}</pre><button type="button" data-copy aria-label="{e(label)}">'
            f'{icon("copy", 18, "no")}{icon("check", 18, "yes")}</button></div>')
