"""Offline reader. All repository text is escaped, including snippets."""
from base64 import b64encode
from html import escape as e
from pathlib import Path
from urllib.parse import quote
import hashlib

HERE = Path(__file__).parent

# Monoline icons, 24 by 24 coordinates.
ICONS = {
 'layers':'M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',
 'search':'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6',
 'key':'M21 8a6 6 0 0 1-8 5.7L9 18H6v3H2v-5l7-7A6 6 0 1 1 21 8ZM16 7h.1',
 'lock':'M5 10h14v11H5ZM8 10V7a4 4 0 1 1 8 0v3M12 15v2',
 'terminal':'M2 4h20v16H2ZM6 9l3 3-3 3M12 15h5',
 'settings':'M3 6h6m4 0h8M3 18h10m4 0h4M3 12h2m4 0h12M9 4h4v4H9ZM5 10h4v4H5ZM13 16h4v4h-4Z',
 'file':'M5 2h9l5 5v15H5ZM14 2v6h5M9 12h6M9 16h6',
 'bell':'M18 9a6 6 0 0 0-12 0c0 6-3 6-3 8h18c0-2-3-2-3-8ZM10 20q2 3 4 0',
 'plug':'M8 2v6m8-6v6M5 8h14v3a7 7 0 0 1-14 0ZM12 18v4',
 'copy':'M8 8h13v13H8ZM4 16H3V3h13v1',
 'folder':'M2 5h8l2 3h10v12H2ZM2 11h20',
 'test':'M9 3h6m-5 0v7L4 20q0 1 2 1h12q2 0 2-1l-6-10V3M8 14h8',
 'retry':'M3 10a9 9 0 1 1 1 6M3 4v6h6M12 7v5l3 2',
 'arrow':'M4 12h16m-6-6 6 6-6 6',
 'ext':'M6 18 18 6M7 6h11v11',
 'info':'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v5m0-9v.5',
 'code':'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
 'branch':'M5 8a3 3 0 1 0 0-6 3 3 0 1 0 0 6ZM5 22a3 3 0 1 0 0-6 3 3 0 1 0 0 6ZM19 10a3 3 0 1 0 0-6 3 3 0 1 0 0 6ZM5 8v8m14-6q0 4-7 4-4 0-5 3',
 'down':'M12 2v13m-5-5 5 5 5-5M4 16v5h16v-5',
 'menu':'M3 5h18M3 12h18M3 19h18',
 'repo':'M5 20a2 2 0 0 1 2-2h13V3H7a2 2 0 0 0-2 2v15a2 2 0 0 0 2 2h13M9 7v5',
 'dots':'M3 12h4m10 0h4M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0Z',
}
NAV = {'credential-display':'lock', 'saved-logins':'key','passphrase-retry':'retry',
       'command-notifications':'bell','diagnostic-report':'file','plugin-recovery':'plug'}


def icon(name):
    path = ICONS.get(name, ICONS['file'])
    return f'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="{path}"/></svg>'


def ext(url, title, css='textlink'):
    return f'<a class="{css}" href="{e(url)}" rel="noreferrer" target="_blank">{e(title)} {icon("ext")}</a>'


def download(raw, filename, title, css='button'):
    body = b64encode(raw).decode()
    return (f'<a class="{css}" href="data:application/octet-stream;base64,{body}" '
            f'download="{e(filename)}">{icon("down")}{e(title)}</a>')


def tablink(row, label, tab, cls=''):
    return f'<a class="{cls}" href="#{row["id"]}/{tab}">{label}</a>'


def excerpt(src, i, repo, commit, row):
    first, last = src['lines']
    url = f'{repo}/blob/{commit}/{quote(src["path"])}#L{first}-L{last}'
    lines = ''.join(f'<span data-line="{j}">{e(line)}\n</span>'
                    for j,line in enumerate(src['excerpt'].split('\n'), first))
    label = {'settings':'Defaults', 'code':'Implementation', 'guide':'Documentation', 'test':'Test'}[src['kind']]
    return f'''<details id="src-{row["id"]}-{i}" class="snippet" {"open" if i==1 else ""}>
    <summary><small>{label} · Lines {first}–{last}</small><b>{e(src["path"])}</b></summary>
    <div class="pad"><p>{e(src["explain"])}</p><pre tabindex="0"><code>{lines}</code></pre>
    <div class="row"><code>Git blob {src["blob"][:12]}</code>{ext(url,"View exact lines on GitHub")}</div></div>
    </details>'''


def history(event, repo, state):
    kind, value = event['kind'], event['id']
    if kind == 'issue':
        link = ext(f'{repo}/issues/{value}',f'Issue #{value} · {state["issues"].get(str(value), "state unknown")}')
    elif kind == 'commit':
        link = ext(f'{repo}/commit/{value}',value[:12])
    else:
        link = ext(f'{repo}/releases/tag/{value}',value)
        if 'compare' in event:
            link += ' &nbsp; ' + ext(f'{repo}/compare/{event["compare"]}...{value}','Compare on GitHub')
    return f'<li><h3>{e(event["label"])}</h3><p>{e(event["detail"])}</p>{link}</li>'


def render_card(record, digest, raw, state, decl, mode, single):
    r, p = record, record['release']
    key, name, tag, commit = r['project'], e(p['name']), p['tag'], p['commit']
    repo = 'https://github.com/' + p['repo']
    issue = r['id']
    run = r['run']
    changed = sorted({s['path'] for s in r['sources'] if state['main_files'].get(s['path']) != s['blob']})
    latest = state['latest_tag']
    checked = state['checked_at'][:10]
    license_name = 'COPYING' if key == 'flickterm' else 'LICENSE' 
    review = bool(changed or tag != latest)
    review_label = ('Review needed' if review else 'Cited files unchanged')
    info = (f'{len(changed)} cited file(s) differ or could not be compared.' if changed else
            'All cited files matched the release at the observed branch commit.')
    if tag != latest:
        info += f' The latest release was {latest}. This answer only covers {tag}.'
    tabs = [('overview','Overview'), ('source',f'Source <em>{len(r["sources"])}</em>'),('tests','Test evidence')]
    if r['history']:
        tabs.append(('history','History'))
    tabs.append(('verify','Verify'))
    nav = ''.join(tablink(r, label, tab,'tab') for tab, label in tabs)
    steps, snippets, tests = [], [], []
    for i,src in enumerate(r['sources'],1):
        snippets.append(excerpt(src, i, repo, commit, r))
        if 'step' in src:
            step = src['step']
            label = (f'<span class="stephead"><i>{icon(step["icon"])}</i><small>0{len(steps)+1}</small>'
                     f'{icon("ext")}</span><b>{e(step["title"])}</b><span>{e(step["detail"])}</span>')
            steps.append(tablink(r,label,'source/'+str(i),'step'))
        if src['kind']=='test':
            title = f'{e(src["path"])} · L{src["lines"][0]}–{src["lines"][1]}'
            tests.append(f'<div class="testref"><p>{e(src["explain"])}</p>'
                         + tablink(r,title,'source/'+str(i),'textlink')+'</div>')
    flow = ''
    if steps:
        flow = ('<div class="row flowheading"><h2>How it works</h2><span class="hint">Select a step to see the code</span></div>'
                +'<div class="flow">'+f'<span class="arrow">{icon("arrow")}</span>'.join(steps)+'</div>')
    if run:
        job = f'{repo}/actions/runs/{run["workflow"]}/job/{run["job"]}'
        run_title = e(run['platform'])
        brief = 'Recorded job result'
        result = (f'<h2>{run_title}</h2><p>{e(run["result"])}</p>'
                  +ext(job,'Open GitHub Actions job')+
                  '<p class="muted">This is a saved summary. The portal did not rerun the job. Logs may expire.</p>')
    else:
        run_title = 'Test source only'
        brief = 'No run linked'
        result = ('<h2>No run linked</h2><p>The repository includes test code for this behavior. '
                  'This record has no job result for the selected release.</p>')
    fix = ''
    if r['history']:
        fix = ('<section data-tab="history"><h2>Public history</h2><ol>'
               +''.join(history(ev,repo,state) for ev in r['history'])+
               f'</ol><p class="muted">Issue status was checked on {checked}. '
               'An open issue may cover more than one change.</p></section>')
    if state['advisories'] is None:
        advisories = 'Public advisory status was unavailable.'
    elif not state['advisories']:
        advisories = 'The repository returned no published advisories at this check.'
    else:
        advisories = 'Public repository advisories · ' + ' · '.join(
            ext(f'{repo}/security/advisories/{item}',item) for item in state['advisories'])
    trust, trust_link = '', ''
    if mode == 'publisher':
        url = '../../trust.md' if single else f'{key}/trust.md'
        trust_link = ext(url, 'TRUST.md', 'repo')
        trust = ('<h3>TRUST.md</h3><p>Publisher declaration. No assessments are issued.</p>'
                 + download(decl, key+'-trust.md', 'Download TRUST.md')
                 + ' &nbsp; ' + ext(url, 'Open public declaration'))
    back = (f'<a class="button" href="../../../answers.html#{issue}">All questions</a>' if single else
            f'<button class="menu" aria-label="Browse questions" aria-expanded="false">{icon("menu")}</button>')
    alert = (f'<div class="warning"><b>Review needed</b> · {e(info)}</div>' if review else '')
    artifacts = download(raw,issue+'.json','Record JSON','button export')
    return f'''<article data-id="{issue}" data-project="{key}">
    <header>{back}<div class="crumb"><strong>{name}</strong><span class="tag">{tag}</span><span class="topic">/ &nbsp; {e(r["topic"])}</span></div>
    <div class="actions">{ext(repo+"/tree/"+commit,"Repository","repo")}{trust_link}{artifacts}</div></header>
    <div class="content">
    {alert}<div class="meta">{icon('dots')}{ext(repo+"/commit/"+commit,commit[:10])} <span>·</span> {e(p['release_date'])}</div>
    <h1>{e(r["question"])}</h1><p class="lead">{e(r['summary'])}</p>
    <nav class="tabs" aria-label="Evidence views">{nav}</nav>
    <section data-tab="overview">{flow}
    <div class="limits">{icon('info')}<div><h3>What this leaves open</h3><p>{e(r['limits'])}</p></div></div>
    <div class="row evidenceheading"><h2>Evidence</h2></div>
    {tablink(r, icon("test")+f'<b>{run_title}</b><span>{brief}</span>'+icon('arrow'),'tests','line')}
    {tablink(r, icon("branch")+f'<b>{review_label}</b><span>{checked}</span>'+icon('arrow'),'verify','line')}
    </section>
    <section data-tab="source"><h2>Source at {tag}</h2><p>Each excerpt comes from the selected commit. Expand a file to see its lines.</p>
    {''.join(snippets)}<p class="muted">Excerpts from {ext(repo+'/tree/'+commit,p["repo"])} · {ext(repo+'/blob/'+commit+'/'+license_name,'License')}</p></section>
    <section data-tab="tests">{result}<div class="note"><h3>What to check</h3><p>{e(r['check'])}</p></div>
    <h2>Test code</h2>{''.join(tests) or '<p>No test source in this record.</p>'}</section>
{fix}
    <section data-tab="verify"><h2>Check the source yourself</h2>
    <p>From the generator directory, use a local clone of {ext(repo,p['repo'])} containing {tag}. Adjust the path to your clone.</p>
    <pre class="command"><code>python3 -m portal verify --project {key} --git ../{e(p['repo'].split('/')[1])}</code></pre>
    <p>This checks the release tag, commit, file IDs and exact excerpt bytes for the project. A match cannot establish that the explanation is complete or that a test passed.</p>
    <h3>Record SHA-256</h3><p>Download the JSON and compare its digest with a copy you obtained independently.</p>
    <pre class="command"><code>{digest}</code></pre>
    <h3>Repository snapshot · {checked}</h3><p>{e(info)} {ext(repo+"/tree/"+state["main_sha"],"Branch snapshot")}</p>
    <p>{advisories} This check does not assess the presence of vulnerabilities.</p>{trust}</section>
    </div></article>'''


def page(cards, snapshot, declarations, mode, single=False, explorer=False, pilot=False, agents=False, automatic=False, generated=False, desktop=False, repositories=None, show_trials=False, show_releases=False, show_comparison=False, show_recovery=False, show_onboarding=False, show_history=False, show_guide=False, show_reviews=False):
    sidebar = ''
    groups = {}
    articles = []
    for r,digest,raw in cards:
        key = r['project']
        p = r['release']
        if key not in groups:
            groups[key] = [f'<div class="group"><h2>{e(p["name"])}<small>{p["tag"]}</small></h2>']
        groups[key].append(f'<a class="item" href="#{r["id"]}" data-filter="{e(p["name"]+" "+r["question"]+" "+r["title"]+" "+r["topic"]+" "+r["short"])}">'
                           +icon(NAV.get(r['id'],'file'))+e(r['title'])+'</a>')
        articles.append(render_card(r,digest,raw,snapshot[key],declarations.get(key),mode,single))
    if not single:
        links = ''
        if show_guide:
            links += '<a class="item" href="guide/index.html">'+icon('repo')+'Documentation</a>'
        if repositories:
            links += '<a class="item" href="projects/index.html">'+icon('layers')+'Repository reports</a>'
            for slug, item in sorted(repositories.items()):
                if slug not in groups:
                    links += (f'<a class="item" href="projects/{slug}/index.html">'+icon('code')
                              +e(item['project']['name'])+' · Source report</a>')
        if show_comparison:
            links += '<a class="item" href="releases/compare.html">'+icon('branch')+'Compare releases</a>'
        if show_releases:
            links += '<a class="item" href="releases/index.html">'+icon('layers')+'Release history rehearsal</a>'
        if show_reviews:
            links += '<a class="item" href="reviews/index.html">'+icon('file')+'Source reviews</a>'
        if show_onboarding:
            links += '<a class="item" href="onboarding/index.html">'+icon('code')+'Independent project trials</a>'
        if show_recovery:
            links += '<a class="item" href="recovery/index.html">'+icon('test')+'Recovery drill</a>'
        if show_trials:
            links += '<a class="item" href="verification/index.html">'+icon('test')+'Verification trials</a>'
        if explorer:
            links += '<a class="item" href="architecture/index.html" id="explore">' + icon('branch')+'Architecture &amp; coverage</a>'
            links += '<a class="item" href="architecture/index.html#sshpilot/release/evidence" id="auto-link">' + icon('test')+'Automated evidence</a>'
        if pilot:
            links += '<a class="item" href="investigations/index.html">' + icon('file')+'Release investigations</a>'
        if desktop:
            links += '<a class="item" href="desktop/index.html">'+icon('test')+'Linux desktop tests</a>'
        if generated:
            links += '<a class="item" href="investigations/generated.html#integration">'+icon('test')+'Local integration tests</a>'
            links += '<a class="item" href="investigations/generated.html">'+icon('test')+'Generated behavior tests</a>'
        if automatic:
            links += '<a class="item" href="automatic/index.html">'+icon('test')+'Daily findings</a>'
        if agents:
            links += '<a class="item" href="agents/index.html">' + icon('code')+'Use your own agent</a>'
        if show_history:
            links += '<a class="item" href="history/index.html">' + icon('retry')+'Release history</a>'
        if links:
            links = '<nav class="more" aria-label="Explore">'+links+'</nav>'
        sidebar = f'''<aside><div class="brand"><i>{icon("layers")}</i>Software evidence
        <button aria-label="Close navigation" class="close">×</button></div>
        <label class="search">{icon("search")}<input type="search" aria-label="Search questions" placeholder="Search questions"><kbd>/</kbd></label>
        <nav aria-label="All questions">{''.join(''.join(g)+'</div>' for g in groups.values())}</nav>
        <p class="empty" hidden>No matching questions</p>
        {links}<div class="base">{icon('file')}{len(cards)} questions · {len(set(groups)|set(repositories or {}))} projects</div></aside><div class="shade"></div>'''
    title = e(cards[0][0]['question']) if single else 'Software evidence'
    css = (HERE/'style.css').read_text(encoding='utf-8')
    js = (HERE/'reader.js').read_text(encoding='utf-8')
    script_hash = b64encode(hashlib.sha256(js.encode()).digest()).decode()
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'">
<title>{title}</title><style>{css}</style></head>
<body class="{'single' if single else 'all'}">{sidebar}<main>{''.join(articles)}</main><script>{js}</script></body></html>'''.encode()
