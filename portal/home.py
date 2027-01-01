"""The front page: what the site is, the reviewed projects, then every other section that was built."""
import json
from html import escape as e

from . import qa_page, shell
from .shell import chip, codebox, icon, meter, ring, tile

CSS = """
.src{display:inline-flex;align-items:center;gap:5px;font-size:.75rem;font-weight:700;border-radius:6px;padding:2px 8px;
background:var(--se-fill);color:var(--se-muted)}.src.ai{background:var(--se-viosoft);color:var(--se-vio)}
.src.person{background:var(--se-greensoft);color:var(--se-green)}
.hero{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:40px;align-items:center;padding:24px 0 8px}
.hero p.lead{color:var(--se-muted);font-size:1.06rem;max-width:560px;margin:16px 0 22px}
.sample{padding:18px}.sample pre{margin:12px 0;padding:12px 14px;border-radius:8px;background:var(--se-code);
color:var(--se-codeink);font-size:.78rem;line-height:1.55;white-space:pre-wrap;max-height:9.5em;overflow:hidden}
.steps{display:flex;flex-wrap:wrap;gap:12px;align-items:stretch}.steps>.card{flex:1 1 240px;padding:20px}
.steps>svg{align-self:center;color:var(--se-muted)}.steps h3{margin:10px 0 6px}
.proj{display:flex;align-items:center;gap:12px}.proj small{display:block;color:var(--se-muted);font-weight:400}
.agent{background:var(--se-viosoft);border-radius:14px;padding:24px;display:grid;
grid-template-columns:minmax(0,1fr) minmax(0,1.9fr);gap:24px;align-items:center}
.agent h2{display:flex;align-items:center;gap:12px}.agent .tile{background:var(--se-vio);color:var(--se-surface)}
a.sect{display:flex;gap:14px;padding:18px;color:var(--se-ink)}a.sect:hover{text-decoration:none;border-color:var(--se-strong)}
a.sect b{display:block}a.sect span.d{display:block;font-size:.875rem;color:var(--se-muted)}
@media(max-width:860px){.hero,.agent{grid-template-columns:minmax(0,1fr)}.steps>svg{display:none}}
"""

# key in the site catalog or flag name, address, icon, tone, name, one line of help
EVIDENCE = (
    ('answers', 'answers.html', 'clipboard-check', 'teal', 'Maintainer answers',
     'Questions answered by an app’s own maintainer, each backed by code and tests.'),
    ('repositories', 'projects/index.html', 'layers', 'teal', 'Repository reports',
     'What an automatic scan found in each project’s code.'),
    ('explorer', 'architecture/index.html', 'boxes', 'teal', 'Architecture and coverage',
     'Every place the code touches the network, files, passwords or other programs.'),
    ('automatic', 'automatic/index.html', 'activity', 'teal', 'Daily findings',
     'One automatic check per app per day, with its result.'),
    ('history', 'history/index.html', 'history', 'teal', 'Release history',
     'Earlier answers kept unchanged, with later corrections.'),
    ('comparison', 'releases/compare.html', 'git-compare-arrows', 'teal', 'Compare releases',
     'One reported problem followed from the report to the fix.'),
    ('releases', 'releases/index.html', 'file-text', 'teal', 'Release history rehearsal',
     'A practice run of publishing, correcting and keeping old statements.'),
    ('agents', 'agents/index.html', 'users', 'teal', 'Use your own agent',
     'Hand a prepared request to your own AI agent and check its reply.'),
    ('onboarding', 'onboarding/index.html', 'package', 'teal', 'Independent project trials',
     'The same reports for two projects that are not ours.'),
)
TESTS = (
    ('pilot', 'investigations/index.html', 'scan-search', 'rose', 'Release investigations',
     'Step-by-step checks of single features in a released version.'),
    ('desktop', 'desktop/index.html', 'monitor', 'rose', 'Linux desktop tests',
     'The released apps driven on a throwaway desktop.'),
    ('generated', 'investigations/generated.html#integration', 'flask-conical', 'rose', 'Local integration tests',
     'Release code run against a real local service.'),
    ('generated', 'investigations/generated.html', 'list-checks', 'rose', 'Generated behavior tests',
     'Many input combinations run against release functions.'),
    ('trials', 'verification/index.html', 'eye', 'rose', 'Checks on the checker',
     'Trials showing the tool rejects altered evidence.'),
    ('recovery', 'recovery/index.html', 'refresh-cw', 'rose', 'Recovery drill',
     'A damaged copy of the site detected and restored.'),
)


def _card(group, tone, href, name, mark, text, outside=False):
    rel = ' rel="noreferrer"' if outside else ''
    return (f'<a class="card sect" href="{e(href)}"{rel}>{tile(mark, tone)}<span><span class="eyebrow c-{tone}">'
            f'{group}</span><b>{name}</b><span class="d">{text}</span></span></a>')


def _sample(reviews):
    """A real statement with its quoted code, from the first published review."""
    if not reviews:
        return ''
    catalog = json.loads(reviews['catalog.json'])
    for row in catalog['reviews']:
        report = json.loads(reviews[row['slug'] + '/report.json'])
        for q, a in zip(report['request']['questions'], report['answers'], strict=True):
            for claim in a['claims']:
                if not claim['citations'] or len(claim['answer']) > 170:
                    continue
                text = claim['citations'][0]['text']
                checked = (chip('Checked by a reviewer', 'ok') if claim['meaning'] == 'supported'
                           else chip('Not yet checked by a reviewer', 'warn'))
                return (f'<div class="card sample"><div class="row nw">{tile("globe")}<div><div class="small mute">'
                        f'Example answer · {e(row["repo"])} {e(row["tag"] or "")}</div><b>{e(q["question"])}</b></div></div>'
                        f'<p style="margin-top:12px">{qa_page.source(report["agent"])}</p>'
                        f'<p style="margin-top:6px">{e(claim["answer"])}</p><pre>{e(text)}</pre>'
                        f'<div class="row">{chip("Quote confirmed", "ok")}{checked}</div></div>')
    return ''


def _reviews(reviews):
    if not reviews:
        return ('', '<p class="help">This build has no code reviews. The sections below list what it does have.</p>')
    catalog = json.loads(reviews['catalog.json'])
    rows, claims, checked, rejected = [], 0, 0, 0
    newer = {c['repo']: c for c in catalog['comparisons']}
    for row in catalog['reviews']:
        report = json.loads(reviews[row['slug'] + '/report.json'])
        rejected += report['counts']['rejected_claims']
        done = row['claims'] - row['unreviewed']
        claims += row['claims']
        checked += done
        share = 100 * done / row['claims'] if row['claims'] else 0
        who = ''
        if row['reviewers']:
            kinds = {name.rsplit('(', 1)[-1].rstrip(')') for name in row['reviewers'] if name.endswith(')')}
            who = ', by a model' if kinds == {'model'} else ', by a person' if kinds == {'human'} else ''
        tone = 'ok' if done else 'warn'
        notes = []
        compare = newer.get(row['repo'])
        if compare and compare['tag'] != row['tag']:
            notes.append(f'<a href="reviews/compare/{e(compare["slug"])}/index.html">Newer version {e(compare["tag"])}</a>')
        elif compare:
            notes.append(f'<a href="reviews/compare/{e(compare["slug"])}/index.html">Changes since {e(compare["old_tag"])}</a>')
        if row['second_reader']:
            notes.append('Two AI scanners compared')
        rows.append(
            f'<tr><th scope="row"><div class="proj">{tile("package")}<div>'
            f'<a href="reviews/{e(row["slug"])}/index.html">{e(row["repo"])}</a>'
            f'<small>Read by {"AI scanner " if row.get("reader_kind", "model") == "model" else "a person, "}'
            f'{e(row["reader"])}</small></div></div></th><td data-l="Version">{e(row["tag"] or row["commit"][:10])}</td>'
            f'<td class="num" data-l="Statements">{row["claims"]}</td><td style="min-width:170px">{meter(share, tone)}'
            f'<div class="small c-{tone}" style="font-weight:600;margin-top:6px">{done} of {row["claims"]}{who}</div></td>'
            f'<td class="small mute">{" · ".join(notes)}</td></tr>')
    total = claims + rejected
    quoted = 100 * claims / total if total else 0
    seen = 100 * checked / claims if claims else 0
    stats = ('<div class="grid g4" style="margin-top:24px">'
             f'<div class="card stat">{tile("package")}<div><b>{len(rows)}</b><span>projects reviewed</span></div></div>'
             f'<div class="card stat">{tile("message-square-text", "vio")}<div><b>{claims}</b>'
             '<span>statements about their code, written by AI scanners unless labelled otherwise</span></div></div>'
             f'<div class="card stat">{ring(quoted, "green", "Share of quotes confirmed")}<div><b>{quoted:.0f}%</b>'
             '<span>of quotes confirmed by the tool</span></div></div>'
             f'<div class="card stat">{ring(seen, "ambermid", "Share checked by a reviewer")}<div><b>{seen:.0f}%</b>'
             '<span>checked by a reviewer so far</span></div></div></div>')
    table = ('<p class="help">One row per reviewed version. The bar shows how many statements a reviewer has '
             'checked. Open a project to read its answers.</p>'
             '<div class="card scroll"><table class="tbl stack"><thead><tr><th scope="col">Project</th>'
             '<th scope="col">Version</th><th scope="col" class="num">Statements</th>'
             '<th scope="col">Checked by a reviewer</th><th scope="col">Notes</th></tr></thead><tbody>'
             + ''.join(rows) + '</tbody></table></div>'
             f'<p style="margin-top:14px"><a href="reviews/index.html">All reviews and version comparisons '
             f'{icon("arrow-right", 16)}</a></p>')
    return stats, table


def prompt(address, project=None):
    """The one line a person pastes into an AI chat."""
    target = f'{address}llms.txt' if address else 'the llms.txt file of this site'
    first = f'Before I install {project}, read' if project else 'Read'
    return (f'{first} {target} and tell me what its code review found, what nobody has checked yet, '
            'and what is still open.')


def render(present, reviews=None, address=None):
    """``present`` names the sections of this build. ``reviews`` holds the review section's files."""
    info = shell.site()
    stats, table = _reviews(reviews)
    project = json.loads(reviews['catalog.json'])['reviews'][0]['repo'] if reviews else None
    step = ('<div class="card"><div class="row">{tile}<b class="small c-{tone}">Step {n}</b></div>'
            '<h3>{title}</h3><p class="mute">{text}</p></div>')
    arrow = icon('arrow-right', 22)
    steps = arrow.join((
        step.format(tile=tile('message-square-text', 'vio'), tone='vio', n=1, title='An AI scanner writes statements',
                    text='It studies the code and writes short facts, one at a time, quoting the lines it relied on.'),
        step.format(tile=tile('circle-check', 'ok'), tone='ok', n=2, title='A tool confirms every quote',
                    text='Each quoted line must exist in that exact version. Invented or outdated quotes are rejected.'),
        step.format(tile=tile('user-check', 'teal'), tone='teal', n=3, title='A reviewer checks the meaning',
                    text='A named reviewer compares each statement with the code. Until then it is the AI scanner’s word.')))
    evidence = ''.join(_card('Evidence', tone, href, name, mark, text)
                       for key, href, mark, tone, name, text in EVIDENCE if present.get(key))
    tests = ''.join(_card('Test results', tone, href, name, mark, text)
                    for key, href, mark, tone, name, text in TESTS if present.get(key))
    docs = ''
    if present.get('guide'):
        docs += _card('Docs', 'warn', 'guide/index.html', 'Documentation', 'book-open',
                      'How to read a report, repeat a check and review your own project.')
    add = ''
    if present.get('setup'):
        add = f'\n<a class="btn" href="{shell.SETUP_PAGE}">{icon("rocket")}Add your project</a>'
        docs += _card('Your project', 'teal', shell.SETUP_PAGE, 'Add your project', 'rocket',
                      'Get a review page for your own project with one file. No coding needed.')
    docs += _card('For AI agents', 'vio', shell.AGENTS_PAGE, 'Agent setup and data', 'bot',
                  'One-line prompts and direct data links for AI assistants.')
    if info['repository']:
        docs += _card('Source', 'accent', info['repository'], 'Source code on GitHub', 'code',
                      'The tool that builds and checks this site. Open source.', outside=True)
    empty = '<p class="help">This build has none.</p>'
    body = f"""
<section class="hero"><div>{chip('Code reviews you can check yourself', 'vio', 'file-check')}
<h1 style="margin-top:14px">See what an app’s code really does before you trust it.</h1>
<p class="lead">Each review answers the same 15 questions about one version of a project: what it connects to,
where it keeps passwords, which programs it starts. Every answer shows the exact lines of code behind it.</p>
<div class="row"><a class="btn primary" href="#reviews">{icon('search')}Browse reviewed projects</a>
<a class="btn" href="{shell.AGENTS_PAGE}">{icon('bot')}Connect your AI agent</a>{add}</div></div>
{_sample(reviews)}</section>
{stats}
<section class="sec"><h2>How a review is made</h2>
<p class="help">Three steps. Each adds a label to every answer, so you can see how much weight it can bear.</p>
<div class="steps">{steps}</div>
<p class="small mute" style="margin-top:12px">{icon('triangle-alert', 15)} A review is not a security audit.
It shows what was found, never that nothing else exists.</p></section>
<section class="sec" id="reviews"><h2>Reviewed projects</h2>{table}</section>
<section class="sec agent"><div><h2>{tile('bot')}Connect your AI agent</h2>
<p style="margin:10px 0">Your AI assistant can read these reviews directly. No account, no key, nothing to install.
Paste this line into any AI chat.</p>
<a href="{shell.AGENTS_PAGE}"><b>All setup options {icon('arrow-right', 16)}</b></a></div>
{codebox(prompt(address, project), 'Copy the prompt')}</section>
<section class="sec" id="evidence"><h2>Evidence</h2>
<p class="help">Records you can inspect for the projects this site covers. Each card opens one kind of record.</p>
<div class="grid g4">{evidence}</div>{'' if evidence else empty}</section>
<section class="sec" id="tests"><h2>Test results</h2>
<p class="help">Recorded runs of released code, and trials that show the checking tool catches altered evidence.</p>
<div class="grid g4">{tests}</div>{'' if tests else empty}</section>
<section class="sec" id="docs"><h2>Docs and source</h2>
<p class="help">Guides for people, setup for AI agents and the code behind the site.</p>
<div class="grid g4">{docs}</div></section>
"""
    return shell.page(info['name'], body, home='', css=CSS, script=shell.COPY_JS).encode()
