"""One offline review page per release. The static sections work without scripts."""

from base64 import b64encode
from collections import Counter
from hashlib import sha256
from html import escape as e
from pathlib import Path
from urllib.parse import quote

from .architecture import CATEGORIES
from .core import encode, sha
from .review_navigation import navigation

HERE = Path(__file__).parent
QUESTIONS = {
    'process': 'Which inputs can influence the executable and arguments?',
    'credentials': 'Where are secrets stored, displayed or cleared?',
    'network': 'Which endpoints receive data and how are peers authenticated?',
    'plugin': 'Who chooses the code that runs and what permissions does it inherit?',
    'file-write': 'Which destinations can be changed or replaced?',
    'logging': 'Could logs or notifications contain private data?',
    'clipboard': 'What reaches the clipboard and how long does it remain there?',
}


def _source(base, path, line=None, label=None):
    url = base + quote(path, safe='/') + (f'#L{line}' if line else '')
    text = label or (path + (f' · L{line}' if line else ''))
    return f'<a href="{e(url)}">{e(text)}</a>'


def _measurements(tests):
    results = {}
    for row in (tests or {}).get('results', []):
        name = row['function']
        key = (row['path'], name, row['line'], row['end'])
        anchor = 'fn-' + sha(encode([row['path'], name, row['contract']]))[:20]
        counts = Counter(case['outcome'] for case in row['cases'])
        results.setdefault(key, []).append(
            [
                anchor,
                f'{counts["pass"]} passed · {counts["fail"]} failed · {counts["error"]} errors',
            ]
        )
    return results


def _features(base, index, measured):
    rows = []
    coverage = index['artifacts'].get('coverage')
    for i, feature in enumerate(index['profile'].get('features', [])):
        steps, linked, seen = [], [], set()
        criteria = ''.join(f'<li>{e(x)}</li>' for x in feature['criteria'])
        for step, target in zip(feature['steps'], index['routes'][i], strict=True):
            path, name, line, detail = step
            data = (coverage or {}).get('files', {}).get(path, {})
            status = (
                'Line reached'
                if line in data.get('hit', [])
                else 'Line missed'
                if line in data.get('miss', [])
                else 'No line measurement'
            )
            steps.append(
                f'<li><p>{e(detail)}</p><a class="inspect" href="#fn-{target}">{e(name)}</a> · '
                f'{_source(base, path, line)}<br><small>{status}</small></li>'
            )
            if target in seen:
                continue
            seen.add(target)
            for anchor, text in measured.get(str(target), []):
                linked.append(
                    f'<li>{e(name)} · <a href="behavior.html#{anchor}">Isolated cases · {text}</a></li>'
                )
            refs = index['references'].get(name.split('.')[-1], [])
            if refs:
                items = []
                for test, pos, case, skipped in refs[:8]:
                    ref = _source(base, index['tests'][test]['path'], pos, f'{case} · L{pos}')
                    items.append(
                        f'<li>{ref}'
                        + (' · skip or expected-failure marker' if skipped else '')
                        + '</li>'
                    )
                count = '1 name match' if len(refs) == 1 else f'{len(refs)} name matches'
                body = f'<ul>{"".join(items)}</ul>'
                if len(refs) > 2:
                    body = f'<details><summary>Inspect test calls</summary>{body}</details>'
                linked.append(f'<li><a href="#fn-{target}">{e(name)}</a> · {count}{body}</li>')
        context = 'No workflow run verified.'
        if coverage and coverage['shared'][i] is None:
            context += ' No per-test contexts supplied.'
        elif coverage:
            shared = coverage['shared'][i]
            context += (
                f' {shared} named test context{"s" if shared != 1 else ""} reached every listed line. '
                'Line hits cannot establish order, interaction or successful assertions.'
            )
        evidence = (
            f'<ul>{"".join(linked)}</ul>'
            if linked
            else '<p>No matching test call or isolated result found.</p>'
        )
        rows.append(f"""<details class="feature" id="flow-{i}"><summary>{e(feature['title'])}</summary>
<div class="body"><p class="notice">{context}</p>
<h3>Acceptance criteria</h3><ul>{criteria}</ul>
<h3>Which tests mention these steps?</h3>
<p>Test calls below share a name with a step. Inspect the receiver and assertions. Each list shows up to eight matches.</p>
{evidence}<h3>Follow the source</h3>
<p>The profile supplies the order and explanation. The scanner checks each line against the named function.
Branches and asynchronous handoffs need review.</p><ol class="steps">{''.join(steps)}</ol></div></details>""")
    return (
        ''.join(rows)
        or '<p>Purpose and workflows await a project profile. Start with the detected controls above.</p>'
    )


def _test_changes(base, report):
    other = f'https://github.com/{report["project"]["repo"]}/blob/{report["snapshot"]["commit"]}/'
    items = []
    for mode in ('removed', 'modified', 'added'):
        for path in report['review']['test_changes'][mode]:
            refs = []
            if mode != 'added':
                refs.append(_source(base, path, label='Release'))
            if mode != 'removed':
                refs.append(_source(other, path, label='Comparison'))
            items.append(f'<li>{mode.title()} · {e(path)} · {" / ".join(refs)}</li>')
    return (
        f'<details><summary>Test file changes since the release · {len(items)}</summary>'
        f'<div class="body">Compare the two snapshots for deleted or weakened tests. '
        f'Renames can appear as removals and additions.<ul class="scroll">{"".join(items)}</ul></div></details>'
    )


def _risks(base, report):
    index = report['review']
    alerts = []
    for item in index['findings']:
        row = report['release']['calls'][item['call']]
        why = 'Explicit shell request' if item['rule'] == 'shell-on' else 'Command string API'
        alerts.append(
            f'<li>{why} · <a href="index.html#{row["id"]}">{e(row["symbol"])}</a> · '
            f'{_source(base, row["path"], row["line"])}</li>'
        )
    sarif = index['artifacts'].get('sarif')
    imports = 'No SARIF scan supplied. Dependency vulnerabilities remain unassessed.'
    if sarif:
        imports = (
            f'Supplied SARIF · {e(", ".join(sarif["tools"]))} · {len(sarif["rows"])} locations · '
            f'{sarif["omitted"]} omitted including {sarif["suppressed"]} suppressed. Check the original reports for details and failed scans.'
        )
        for tool, rule, level, path, line in sarif['rows']:
            alerts.append(f'<li>{e(tool)} · {e(rule)} · {e(level)} · {_source(base, path, line)}</li>')
    areas = []
    for key, ids in sorted(index['areas'].items()):
        calls = []
        for i in ids:
            row = report['release']['calls'][i]
            calls.append(
                f'<li><a href="index.html#{row["id"]}">{e(row["symbol"])}</a> · '
                f'{_source(base, row["path"], row["line"])}</li>'
            )
        areas.append(
            f'<details><summary>{e(CATEGORIES[key])} · {len(ids):,}</summary><div class="body">'
            f'<p>{QUESTIONS.get(key, "Which inputs and permissions affect this operation?")}</p>'
            f'<ul class="scroll">{"".join(calls)}</ul></div></details>'
        )
    highlights = (
        f'<h3>Review first · {len(alerts):,}</h3><p>For command strings, check who controls the input and whether a shell is necessary.</p>'
        f'<ul class="scroll">{"".join(alerts)}</ul>'
        if alerts
        else '<p>No explicit shell or command string matches and no imported alerts in scope.</p>'
    )
    return f"""<p>Investigate the inputs and safeguards at each location. A match alone cannot confirm a vulnerability.
An empty list gives no assurance of safety.</p><p>{imports}</p>
{highlights}<h3>Where does the code interact with the system?</h3>{''.join(areas)}"""


def _decisions(base, index):
    rows = []
    for d, result in zip(index['profile'].get('decisions', []), index['decisions'], strict=True):
        links = ''.join(f'<li>{_source(base, path, line)}</li>' for path, line in result['hits'])
        rows.append(f"""<article><strong>{e(d['title'])}</strong><p>{e(result['status'])} ·
{e(d['mode'])} <code>{e(d['symbol'])}</code> in {e(d['scope'])} · {result['files']} files</p>
<ul>{links}</ul></article>""")
    return ''.join(rows) or '<p>No design rules supplied.</p>'


def _duplicates(base, index):
    rows = []
    for group in index['duplicates']:
        links = []
        for j in group:
            fn = index['functions'][j]
            links.append(
                f'<li><a href="#fn-{j}">{e(fn["name"])}</a> · {_source(base, fn["path"], fn["line"])}</li>'
            )
        rows.append(
            f'<details><summary>{e(index["functions"][group[0]]["name"])} · {len(group)} copies</summary>'
            f'<ul>{"".join(links)}</ul></details>'
        )
    return ''.join(rows) or '<p>No matching bodies at this threshold.</p>'


def render(report, tests=None):
    p, index = report['project'], report['review']
    base = f'https://github.com/{p["repo"]}/blob/{p["commit"]}/'
    features = index['profile'].get('features', [])
    observed = ', '.join(CATEGORIES[k].split(' · ')[0].lower() for k in sorted(index['areas']))
    goal = index['profile'].get(
        'goal',
        'Purpose awaits owner review.'
        + (' Detected operations include ' + observed + '.' if observed else ''),
    )
    measured, results = {}, _measurements(tests)
    for i, fn in enumerate(index['functions']):
        key = (fn['path'], fn['name'], fn['line'], fn['end'])
        if key in results:
            measured[str(i)] = results[key]
    coverage = index['artifacts'].get('coverage')
    runtime = (
        f'Supplied coverage.py {e(coverage["version"])} · {len(coverage["files"])} matching paths · '
        f'{coverage["unmatched"]} unmatched.'
        if coverage
        else 'No line coverage supplied.'
    )
    if tests:
        runtime += (
            f' <a href="behavior.html">See isolated test outcomes for {len(measured)} functions</a>.'
        )
    manifests = ''.join(
        f'<li>{_source(base, f["path"])} {e(f["skip"])}</li>' for f in index['manifests']
    )
    markers = ''.join(
        f'<li>{e(label)} · {_source(base, index["tests"][i]["path"], line)}</li>'
        for i, line, label in index['markers']
    )
    missing = index['skipped'] + [f['path'] for f in report['release']['files'] if f['skip']]
    skipped = ''.join(f'<li>{e(path)}</li>' for path in missing)
    unresolved = sum(ev['target'] is None for ev in index['events'])
    payload = {k: index[k] for k in ('functions', 'tests', 'events', 'references')}
    profile = index['profile'] or {
        'repo': p['repo'],
        'commit': p['commit'],
        'goal': '',
        'features': [],
        'decisions': [],
    }
    payload.update(
        external=index['facts']['semantic']['external'],
        edges=index['facts']['semantic']['edges'],
        candidates=[row['hits'] for row in index['graph']['forward'][: len(index['events'])]],
        endpoints=[[r[2], r[3]] for r in index['graph']['effects']],
        base=base,
        measured=measured,
        coverage=(coverage or {}).get('files', {}),
        unassigned=index['unassigned'],
        profile=profile,
        filename=p['id'] + '.json',
    )
    raw = (
        encode(payload).decode().replace('<', r'\u003c').replace('>', r'\u003e').replace('&', r'\u0026')
    )
    script = (HERE / 'review.js').read_text(encoding='utf-8')
    css = (HERE / 'review.css').read_text(encoding='utf-8')
    digest = b64encode(sha256(script.encode()).digest()).decode()
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<title>{e(p['name'])} · Code review</title><style>{css}</style></head>
<body id="top"><header><nav><a href="../index.html">← Repository reports</a><a href="index.html">Source inventory</a>
<a href="report.json" download>Report JSON ↓</a></nav></header>
<main><p class="meta">RELEASE REVIEW &nbsp; / &nbsp; {e(p['tag'])} &nbsp; / &nbsp;
<a href="https://github.com/{p['repo']}/tree/{p['commit']}">{p['commit'][:12]}</a></p>
<h1>{e(p['name'])}</h1><p class="goal">{e(goal)}</p>
<p>Profile statements and acceptance criteria are proposed for owner review. {runtime}</p>
<nav class="jump"><a href="#paths">Action paths</a><a href="#effects">Operations</a><a href="#components">Components</a><a href="#evidence">Evidence</a><a href="#workflows">Workflows · {len(features)}</a><a href="#browse">Functions · {len(index['functions']):,}</a>
<a href="#risks">Risks</a><a href="#design">Design · {len(index['decisions'])}</a>
<a href="#copies">Duplication · {len(index['duplicates'])}</a><a href="#scope">Scope and replay</a></nav>
<section id="browse"><h2>What happens when I use a control?</h2>
<p>{len(index['events']):,} signal and action matches · {unresolved:,} unresolved targets · {len(index['tests']):,} test files read</p>
<div id="finder" hidden><label for="query">Search a feature, control, function or file</label>
<div class="tools"><input id="query" type="search" placeholder="Search by name or path" autocomplete="off">
<select aria-label="Show" id="kind"><option value="all">All results</option><option value="events">Controls and actions</option>
<option value="unassigned">Outside workflows</option><option value="unknown">Unresolved controls</option><option value="functions">Functions</option>
<option value="missing">No test name match</option><option value="measured">Isolated cases</option></select></div>
<p role="status" id="total"></p><div id="list"></div><button id="more" hidden>Show more</button></div>
<noscript>Search the downloaded report JSON for any definition or control. The walkthroughs and findings below work offline.</noscript>
<div id="detail" hidden tabindex="-1"></div></section>
{navigation(index, lambda path, line=None, label=None: _source(base, path, line, label))}
<section id="workflows"><h2>How does each workflow work?</h2>
<p>No workflow run is inferred from a handler call, line hit or passing helper test.</p>{_features(base, index, measured)}
<p>{len(index['unassigned']):,} detected control locations have no matching workflow step. {len(index['legacy'])} unique locations matched legacy steps by line. {len(index['ambiguous'])} ambiguous controls remain unassigned. Select the exact control to create a draft.</p>
<button type="button" id="gaps" hidden>Review unassigned controls</button>
<details id="editor" hidden><summary>Edit a project profile locally</summary>
<div class="body"><p>Changes stay in this tab until you save a draft. Review the exported file and rebuild the site to apply it.
Public reports include the text you enter.</p>
<label for="goal">Project purpose</label><textarea id="goal" maxlength="600" rows="2"></textarea>
<div id="criteria"></div><button type="button" id="save">Save profile draft</button><p id="message" role="status"></p>
</div></details></section>
<section id="risks"><h2>What needs closer inspection?</h2>{_risks(base, report)}
<details><summary>Dependency files · {len(index['manifests'])}</summary><div class="body">
Check package origin, version pins, licenses and maintenance. File discovery alone answers none of these.<ul>{manifests}</ul></div></details>
<details><summary>Skip and expected-failure markers · {len(index['markers'])}</summary>
<div class="body">These source markers may be conditional. Check the test run for actual outcomes.<ul class="scroll">{markers}</ul></div></details>{_test_changes(base, report)}</section>
<section id="design"><h2>Does the code follow the design?</h2>
<p>Rules match call spellings in selected files. Aliases, dynamic dispatch and inactive branches can change the interpretation.</p>
{_decisions(base, index)}</section><section id="copies"><h2>Could these functions share a helper?</h2>
<p>Compare matching bodies, arguments, surrounding state and failure handling. Extract a shared helper only if the contracts agree. Keep a regression test for each caller.</p>
{_duplicates(base, index)}</section><section id="scope"><h2>Scope and replay</h2>
<p>Release roots · {e(', '.join(p['roots']))}. Python syntax trees and C tokens reveal source locations. Control matches cover selected GTK, GLib and Qt patterns. Inferred links stay within a file. Callback factories, macros, inherited methods and other files may require manual inspection.</p>
<p>Test discovery looks across the repository for conventional test files and directories. Matching the last name in a call can include unrelated receivers. A missing match leaves coverage unknown.
Duplicate detection compares substantial Python bodies without docstrings and C token sequences without comments. Literals still affect equality.</p>
<details><summary>Unread or unparsed entries · {len(missing)}</summary><ul>{skipped}</ul></details>
<p>Download <a href="report.json">report.json</a> and use the <a href="index.html">recorded generator and environment</a>.
A full replay checks source and test locations against Git. To compare profiles and imported results, also run the site check with trusted inputs. Imported results are publisher claims.</p>
<pre>python3 -m portal projects verify --project {p['id']} --git ../{p['id']} --report report.json</pre>
<a href="#top">Back to review ↑</a></section></main>
<script type="application/json" id="records">{raw}</script><script>{script}</script></body></html>""".encode()
