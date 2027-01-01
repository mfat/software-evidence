"""A guide file for AI assistants (llms.txt) and the page that tells people how to connect one."""
import json
from html import escape as e

from . import shell
from .home import prompt
from .shell import codebox, icon, tile

PAGE = shell.AGENTS_PAGE
GUIDE = 'llms.txt'
RULES = (
    'Say which version the review covers, and whether a newer version exists.',
    'Keep statements a reviewer checked apart from statements nobody has checked.',
    'List what is still open instead of leaving it out.',
    'Never say an app is safe. The reviews do not claim that.',
    'Say which statements were written by an AI scanner. Do not present them as checked facts.',
)
CSS = """
.top{background:var(--se-viosoft);border-radius:14px;padding:28px;display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);
gap:24px;align-items:center}.top p{max-width:560px;margin-top:10px}
.top ul{list-style:none;margin:0;padding:0;display:grid;gap:10px}.top li{display:flex;gap:10px;align-items:flex-start}
.top li svg{color:var(--se-green);margin-top:3px}
.opt{padding:20px;display:flex;flex-direction:column;gap:12px}.opt h3{font-size:1.15rem}
.rules{margin:10px 0 0;padding-left:1.2rem}.rules li{margin:.45rem 0}
@media(max-width:760px){.top{grid-template-columns:minmax(0,1fr);padding:20px}}
"""


def _reviews(reviews):
    return json.loads(reviews['catalog.json']) if reviews else dict(reviews=[], comparisons=[])


def guide(present, reviews=None, address=None):
    """Plain text for an assistant: what this is, where the data is and how to report it."""
    info = shell.site()
    base = address or ''
    catalog = _reviews(reviews)
    out = [f'# {info["name"]}', '',
           '> Code reviews of open-source projects. An AI scanner (an AI model) answers the same 15 questions about one version '
           'of a project and quotes the exact lines of code behind every statement. A tool then confirms that '
           'each quoted line exists in that version. A statement is only as strong as its labels say.', '']
    if not address:
        out += ['Addresses below are relative to the folder that holds this file.', '']
    out += ['## What the labels mean', '',
            '- `meaning: unreviewed` · the quote exists, but nobody has checked that the statement is right.',
            '- `meaning: supported` · a named reviewer compared the statement with the quoted code and agreed.',
            '- `meaning: incorrect` or `inconclusive` · a reviewer disagreed or could not tell.',
            '- `status: not_found` · the AI scanner found nothing. That does not prove it is absent.',
            '- `uncited_own_code` · call sites in the project’s own code that do this kind of thing and that the '
            'statements do not quote. A large number means the reading is partial.', '',
            '- `source: ai_scanner` · the statement was written by an AI scanner, which is an AI model. `person_self_declared` means a person '
            'who named themselves. `uncited_own_code` and `scanner_call_sites_on_cited_lines` come from '
            'static scanners, programs with fixed rules and no AI. They find call sites and explain nothing.', '',
            '- `scanners` · each static scanner with `enabled` true or false. A scanner that was off, or that read no '
            'file, means call sites are missing. Say so.', '',
            '## When you answer a person', ''] + [f'- {rule}' for rule in RULES] + ['']
    if catalog['reviews']:
        out += ['## Reviews', '',
                f'- [List of reviewed projects and versions]({base}reviews/catalog.json)']
        for row in catalog['reviews']:
            tag = row['tag'] or row['commit'][:12]
            done = row['claims'] - row['unreviewed']
            out.append(f'- [{row["repo"]} {tag}]({base}reviews/{row["slug"]}/brief.json): {row["claims"]} statements, '
                       f'{done} checked by a reviewer. Page for people: {base}reviews/{row["slug"]}/index.html')
        if catalog['comparisons']:
            out += ['', '## Changes between versions', '']
            for row in catalog['comparisons']:
                out.append(f'- [{row["repo"]} {row["old_tag"]} to {row["tag"]}]'
                           f'({base}reviews/compare/{row["slug"]}/diff.json): {row["changed"]} of '
                           f'{row["questions"]} questions changed')
        out += ['', 'Each `brief.json` holds one review in short form: every statement, the file and lines it quotes, '
                'its `meaning` label, the stated limits and a `newer_release` entry. The full record '
                'with the quoted code is `report.json` in the same folder.', '']
    else:
        out += ['## Reviews', '', 'This build has no code reviews.', '']
    other = [(key, path, name) for key, path, name in (
        ('answers', 'answers.html', 'Questions answered by an app’s own maintainer'),
        ('repositories', 'projects/catalog.json', 'Automatic scan reports, as data'),
        ('guide', 'guide/index.html', 'Documentation for people')) if present.get(key)]
    if other or info['repository']:
        out += ['## Also here', '']
        out += [f'- [{name}]({base}{path})' for _, path, name in other]
        if info['repository']:
            out.append(f'- [Source code of the tool]({info["repository"]})')
        out.append('')
    out += ['## Limits', '',
            'A review is not a security audit. It shows what one reading found in one version. Reviewer names are '
            'self-reported. Nothing here is an endorsement by the reviewed projects.', '']
    return '\n'.join(out).encode()


def render(present, reviews=None, address=None):
    info = shell.site()
    catalog = _reviews(reviews)
    first = catalog['reviews'][0] if catalog['reviews'] else None
    project = first['repo'] if first else None
    where = f'{address}{GUIDE}' if address else GUIDE
    chat = prompt(address, project)
    summary = f'Read {where} and summarise the review of {project or "one project"}'
    rule = (f'Before adding or updating a dependency, look it up at {where} and report what its review says '
            'and what is unreviewed.')
    data = [f'curl -s {address or ""}reviews/catalog.json']
    if first:
        data.append(f'curl -s {address or ""}reviews/{first["slug"]}/brief.json')

    def option(n, tone, mark, title, text, boxes):
        return (f'<div class="card opt"><div class="row nw">{tile(mark, tone)}<div><b class="small c-{tone or "accent"}">'
                f'Option {n}</b><h3>{title}</h3></div></div><p class="mute">{text}</p>'
                + ''.join(codebox(box, 'Copy') for box in boxes) + '</div>')
    options = (
        option(1, 'vio', 'message-square-text', 'Paste one line into any AI chat',
               'Works in Claude, ChatGPT, Gemini and others that can open web pages. Replace the project name '
               'with the one you care about.', [chat])
        + option(2, '', 'terminal', 'Run it from a terminal',
                 'For command-line assistants. One line, and the answer prints in your terminal. The first is '
                 'for Claude Code, the second for Codex.',
                 [f'claude -p "{summary}" --allowedTools "WebFetch"', f'codex exec --search "{summary}"'])
        + option(3, 'teal', 'clipboard-check', 'Make it a standing rule',
                 'Add this line to your project’s AGENTS.md or CLAUDE.md. Your coding assistant will then '
                 'check before it adds a dependency.', [rule]))
    if reviews:
        options += option(4, 'rose', 'download', 'Fetch the data yourself',
                          'For scripts and developers. Plain JSON files, no sign-in.', data)
    rows = [(GUIDE, 'A short guide for assistants: what this site is, where the data is and how to read it.')]
    if reviews:
        rows += [('reviews/catalog.json', 'The list of reviewed projects and versions.'),
                 ('reviews/PROJECT/brief.json',
                  'One review in short form: every statement, its code location and whether a reviewer checked it.'),
                 ('reviews/PROJECT/report.json', 'The full record of one review, with the quoted code.')]
        if catalog['comparisons']:
            rows.append(('reviews/compare/PAIR/diff.json', 'What changed between two versions of a project.'))
    table = ''.join(f'<tr><th scope="row"><a href="{e(path)}"><code>/{e(path)}</code></a></th><td>{text}</td></tr>'
                    if '/PROJECT/' not in path and '/PAIR/' not in path else
                    f'<tr><th scope="row"><code>/{e(path)}</code></th><td>{text}</td></tr>' for path, text in rows)
    note = ('' if address else '<p class="alert" style="margin-top:16px">' + icon('info', 16) +
            '<span>This copy does not record its public address. Put the site’s address in front of '
            f'<code>{GUIDE}</code> in the lines below.</span></p>')
    own = ('python3 -m portal qa export OWNER/REPO --git target --tag TAG\n'
           '# give request.json to your AI assistant, save its reply as response.json\n'
           'python3 -m portal qa build response.json --git target --out review')
    setup = (f'<p style="margin-top:12px"><a href="{shell.SETUP_PAGE}">Or set it up without a terminal '
             + icon('arrow-right', 16) + '</a></p>' if present.get('setup') else '')
    docs = ('<a href="guide/index.html">Full guide in the documentation ' + icon('arrow-right', 16) + '</a>'
            if present.get('guide') else '')
    body = f"""<p class="crumb"><a href="index.html">Home</a> / For AI agents</p>
<section class="top"><div><div class="eyebrow c-vio">{icon('bot', 15)} For AI agents</div>
<h1 style="margin-top:8px">Let your AI assistant read the reviews for you.</h1>
<p>Any AI assistant that can open a web page can use this site. There is no account, no key and nothing to
install. Pick the option that matches how you work.</p></div>
<ul><li>{icon('circle-check')}Free and public</li><li>{icon('circle-check')}Works with any AI assistant</li>
<li>{icon('circle-check')}Read-only: it cannot change anything</li></ul></section>{note}
<section class="sec"><h2>Connect in one step</h2>
<p class="help">Each dark box is one complete line. Use the button on its right to copy it.</p>
<div class="grid g2">{options}</div></section>
<section class="sec"><h2>What your assistant will read</h2>
<p class="help">The guide file tells an assistant where everything is and how to interpret it. The other files
are the data, in a form a program can read without guessing.</p>
<div class="card scroll"><table class="tbl stack"><thead><tr><th scope="col">Address</th><th scope="col">What it contains</th>
</tr></thead><tbody>{table}</tbody></table></div></section>
<section class="sec grid g2"><div class="card pad"><div class="row">{tile('triangle-alert', 'warn')}
<h3>What a good answer looks like</h3></div>
<p class="mute" style="margin-top:10px">The guide file asks every assistant to follow these rules. If yours does not,
ask it to.</p><ul class="rules">{''.join(f'<li>{e(rule)}</li>' for rule in RULES)}</ul></div>
<div class="card pad"><div class="row">{tile('file-check')}<h3>Review your own project</h3></div>
<p class="mute" style="margin:10px 0 12px">Three commands produce a review page for any public repository.
Your own AI assistant does the reading.</p>{codebox(own, 'Copy the commands')}{setup}
<p style="margin-top:12px">{docs}</p></div></section>
"""
    return shell.page('For AI agents · ' + info['name'], body, home='', active='agents', css=CSS,
                      script=shell.COPY_JS).encode()
