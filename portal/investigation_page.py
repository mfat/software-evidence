"""Bind individual release observations to the source inventory and render a static report."""
from html import escape as e
from pathlib import Path
from urllib.parse import quote

from . import shell
from . import generated, investigations
from .core import encode, require, sha

LABELS = {'pass':'Passed', 'fail':'Failed', 'error':'Run error'}
GROUPS = {'ssh_credentials':'Passwords and backups','ssh_connections':'Connections and local commands',
          'ssh_storage':'Saved secrets and key passphrases',
          'ssh_requests':'Downloads, network requests and ports',
          'flickterm_pilot':'Plugins, terminal actions and diagnostics',
          'flick_lifecycle':'Plugin startup, callbacks and shutdown',
          'flick_preferences':'Plugin switches, updates and removal',
          'flick_desktop':'Desktop integration and active terminals'}


def bind(inventory, recipe, receipt):
    """Only an exact release record can receive a link. Keep other revisions untouched."""
    origin = receipt['origin']
    base = 'https://github.com/'+origin['repo']
    source = base+'/blob/'+origin['revision']+'/'
    result = dict(schema='software-evidence/investigations/1', execution=receipt, plan=recipe,
                  run=base+f"/actions/runs/{origin['run']}/attempts/{origin['attempt']}",
                  runner=source+'portal/investigations.py', projects={})
    for key,project in inventory['projects'].items():
        release = project['release']
        commit = release['commit']
        repo = 'https://github.com/'+project['repo']
        app = result['projects'][key] = dict(name=project['name'],tag=project['tag'],commit=commit,
            revision=repo+'/commit/'+commit,
            command=f'python3 -B -m portal.investigations --project {key} --git ../{key}', cases=[])
        calls = {}
        for f in release['files']:
            for c in f['calls']:
                if c['category'] in generated.TOPICS:
                    record = generated.record(key,commit,f,c)
                    calls[record['id']] = record,c
        for suite,spec in recipe['suites'].items():
            if spec['project'] != key:
                continue
            require(spec['commit'] == commit, 'Wrong investigation release')
            for case in spec['cases']:
                require(case['record'] in calls,'Investigation missing from inventory')
                record,c = calls[case['record']]
                require(not c['note'] and investigations.covers(case,record), 'Investigation anchor changed')
                ident = case['id']
                outcome = receipt['results'][ident]
                page = 'investigations/index.html#'+ident
                c['investigation'] = dict(id=ident, question=case['question'], outcome=outcome, page=page)
                references = [dict(ref,url=repo+'/blob/'+commit+'/'+quote(ref['path'])+
                                    '#L%d-L%d'%tuple(ref['lines'])) for ref in case['references']]
                app['cases'].append(dict(case,suite=suite,page=page,outcome=outcome,
                    references=references,drivers=[source+f for f in spec['drivers']],
                    inventory=f"architecture/index.html#{key}/release/{record['id']}",
                    location=record))
        expected = {name:count for name,(owner,count,_) in investigations.SUITES.items() if owner==key}
        require(expected.keys() <= GROUPS.keys() and
                {n:len(s['cases']) for n,s in recipe['suites'].items() if s['project']==key} == expected
                and len(app['cases']) == sum(expected.values()), 'Incomplete application investigations')
        project['investigations'] = dict(page='investigations/index.html#'+key,
            passed=sum(item['outcome'] == 'pass' for item in app['cases']),total=len(app['cases']))
    return result


def case_html(c):
    ident = c['id']
    outcome = c['outcome']
    caution = '' if outcome == 'pass' else (
        '<p class="warning">This run did not confirm the finding. The call remains in the review queue.</p>')
    refs = ''.join(f'<li><a href="{e(r["url"])}">{e(Path(r["path"]).name)} · L{r["lines"][0]}–{r["lines"][1]}</a>'
                   f'<br>{e(r["why"])}</li>' for r in c['references'])
    drivers = ' · '.join(f'<a href="{e(url)}">{e(url.split("/")[-1])}</a>' for url in c['drivers'])
    return f'''<article id="{ident}">
<div class="heading"><h3><a href="#{ident}">{e(c['question'])}</a></h3>
<span class="badge {outcome}">{LABELS[outcome]}</span></div>
{caution}<p>{'' if outcome == 'pass' else '<strong>Expected behavior</strong> '}{e(c['finding'])}</p>
<details><summary>Test, source and limits</summary>
<div class="proof"><div><h4>What we tested</h4><p>{e(c['method'])}</p>
<h4>What this leaves out</h4><p>{e(c['limit'])}</p>
<h4>Still open</h4><p>{e(c['open'])}</p></div>
<div><h4>Follow the code</h4><ol>{refs}</ol>
<h4>Test code</h4><p>{drivers}</p>
<a href="../{c['inventory']}">Inspect the original call →</a></div></div>
</details></article>'''


def section(key,app):
    cases = app['cases']
    passed = sum(c['outcome']=='pass' for c in cases)
    rows, links = [], []
    for suite,title in GROUPS.items():
        group = [c for c in cases if c['suite']==suite]
        if group:
            anchor = 'group-'+suite
            links.append(f'<a href="#{anchor}">{e(title)} ({len(group)})</a>')
            rows.append(f'<p class="group" id="{anchor}">{e(title)} · <a href="#{key}">Topics ↑</a></p>')
            rows.extend(map(case_html,group))
    return f'''<section id="{key}">
<div class="heading"><h2>{e(app['name'])} <small>{e(app['tag'])}</small></h2>
<strong>{passed} of {len(cases)} passed</strong></div>
<div class="meta"><a href="{e(app['revision'])}">Release {app['commit'][:12]}</a>
<a href="../architecture/index.html#{key}/release/evidence">All evidence</a>
<a href="../architecture/index.html#{key}/release/queue">Remaining work</a></div>
<nav class="topics" aria-label="{e(app['name'])} topics">{''.join(links)}</nav>
<details class="replay"><summary>Reproduce these tests</summary>
<p>Use the linked evidence revision on Linux with Python 3.12, Git and GCC. Place a clone of the app
containing this release next to the evidence repository. Run this command from the evidence repository.</p>
<code>{e(app['command'])}</code>
<p>The runner reads the release from Git, checks each file digest and reproduces the call IDs before testing.</p></details>
{''.join(rows)}<a class="top" href="#top">Back to both apps ↑</a></section>'''


@shell.dressed('../', 'tests')
def render(report, *, show_generated=False):
    receipt = report['execution']
    origin = receipt['origin']
    revision = 'https://github.com/'+origin['repo']+'/tree/'+origin['revision']
    generated_link = '<a href="generated.html">Generated behavior tests →</a>' if show_generated else ''
    when = receipt['checked'].replace('T',' ').replace('+00:00',' UTC')
    css = Path(__file__).with_name('investigations.css').read_text(encoding='utf-8')
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Release investigations · Software evidence</title><style>{css}</style></head>
<body id="top"><header><nav><a href="../index.html">← Software evidence</a>
<a href="../architecture/index.html">Architecture</a><a href="report.json">Report JSON ↓</a></nav></header>
<main><h1>Release investigations</h1>
<p class="intro">{len(receipt['results'])} questions about SSH Pilot and Flickterm. Each check runs selected release code
with synthetic data and simulated services. A pass covers just the behavior described here.
These checks leave the full desktop apps, real services and other versions untested.</p>
<div class="meta"><a href="{e(report['run'])}">GitHub run {origin['run']} · attempt {origin['attempt']}</a>
<a href="{revision}">Evidence revision {origin['revision'][:12]}</a><a href="{e(report['runner'])}">Test runner</a></div>
<p class="stamp">{e(when)} · Ubuntu 24.04 · Python {e(receipt['python'])}</p>
<nav class="switch"><a href="#sshpilot">SSH Pilot ↓</a><a href="#flickterm">Flickterm ↓</a>{generated_link}</nav>
{''.join(section(k,report['projects'][k]) for k in ('sshpilot','flickterm'))}
</main></body></html>'''.encode()


def add(files, inventory, receipt, origin):
    recipe = investigations.validate(receipt,origin)
    report = bind(inventory,recipe,receipt)
    raw = encode(report)
    files['investigations/report.json'] = raw
    files['investigations/index.html'] = render(report)
    return dict(page='investigations/index.html',path='investigations/report.json',sha256=sha(raw))
