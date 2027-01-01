"""Append-only publications, keyed by the SHA-256 of their canonical JSON.

An entry freezes a single app's index, records, declaration and dated observations.
A daily refresh alone never creates a new publication. Keep historical files in
version control and compare them to a trusted earlier revision to detect truncation.
"""
from collections import defaultdict
from datetime import date as Date
from html import escape
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import quote, urlsplit

from . import shell
from .core import DIGEST, FORMAT, PROJECT, decode, encode, require, sha, unpack_site, validate
from .trust import check_declaration

SCHEMA = 'software-evidence/history/1'


def _metadata(date, note):
    require(isinstance(date, str) and Date.fromisoformat(date).isoformat() == date,
            'Archive date must be YYYY-MM-DD')
    require(isinstance(note, str) and note.strip() and note.isprintable() and len(note) <= 500,
            'Add a public release or correction note of 1 to 500 characters')


def _validate(entry, *, capturing=False):
    _metadata(entry['date'], entry['note'])
    require(entry['schema'] == SCHEMA and (entry['previous'] is None or
            re.fullmatch(DIGEST, entry['previous'])), 'Invalid archive chain')
    index, records = entry['index'], entry['records']
    key = index['project']
    require(re.fullmatch(PROJECT, key) and isinstance(records, list) and records
            and len(records) == len(index['claims']), 'Invalid archived project')
    release = {k: v for k, v in index.items() if k not in ('project', 'claims')}
    validate(dict(schema=1, projects={key: release}, entries=records), {key: entry['observation']})
    require(entry['date'] >= release['release_date'], 'Cannot archive a release before its date')
    for row, ref in zip(records, index['claims']):
        require(row['schema'] == FORMAT and row['release'] == release and
                ref == dict(question_id=row['id'], question=row['question'], digest=sha(encode(row))),
                'Archived record disagrees with its index')
    if 'architecture' in entry:
        from .architecture import _bind
        plan = entry['architecture']
        require(plan['commit'] == release['commit'], 'Archived architecture is from a different release')
        _bind(key, plan, dict(entries=records))
    raw = entry['declaration'].encode('utf-8')
    if capturing:
        check_declaration(raw)
    # Only parse front matter that has passed the same conservative limits as
    # newly generated files. Do not regenerate old prose with today's template.
    import yaml
    from .trust import _preflight
    if not capturing:
        _preflight(raw)
    decl = yaml.safe_load(entry['declaration'].split('\n---\n')[0])
    base = decl['canonical'].removesuffix('/trust.md')
    url = urlsplit(base)
    require(url.scheme == 'https' and url.hostname and not url.hostname.endswith('.invalid')
            and url.path.endswith('/'+key) and decl['canonical'] == base+'/trust.md'
            and decl['companions']['claim_records'] == url.path + '/indexes/' + sha(encode(index)) + '.json'
            and len(decl['subjects']) == len(records), 'Archive declaration targets another index')
    for subject, ref in zip(decl['subjects'], index['claims']):
        digest = ref['digest']
        require(subject['identifier'] == f'{base}/claims/{digest}/' and
                subject['snapshot']['identifier'] == f'{base}/records/{digest}.json' and
                subject['snapshot']['digest'] == dict(algorithm='sha-256', value=digest),
                'Archive declaration targets another record')


def _chains(folder):
    """Return chains oldest first, rejecting edits, forks, or missing parents."""
    folder = Path(folder)
    require(not folder.is_symlink(), 'Archive directory cannot be a link')
    if not folder.exists():
        return {}
    require(folder.is_dir(), 'Expected a publication archive directory')
    grouped = defaultdict(dict)
    for path in sorted(folder.iterdir()):
        require(path.is_file() and not path.is_symlink() and re.fullmatch(DIGEST+r'\.json', path.name),
                'Unexpected archive file')
        raw = path.read_bytes()
        require(sha(raw) == path.stem, f'Changed publication {path.stem}')
        entry = decode(raw)
        require(encode(entry) == raw, 'Noncanonical archive entry')
        _validate(entry)
        project = grouped[entry['index']['project']]
        require(entry['previous'] not in project, 'Forked publication history')
        project[entry['previous']] = (path.stem, entry)

    chains = {}
    for key, group in grouped.items():
        series = chains[key] = []
        prior, pins = None, {}
        while prior in group:
            digest, item = group.pop(prior)
            index = item['index']
            require(not series or series[-1][1]['date'] <= item['date'], 'Backdated publication')
            require(pins.setdefault(index['tag'], index['commit']) == index['commit'],
                    'Release tag moved in publication history')
            series.append((digest, item))
            prior = digest
        require(not group, f'Missing ancestor for {key}')
    return chains


def capture(site: Path, folder: Path, *, date: str, note: str, plans=None) -> list[str]:
    """Freeze each changed project after validating its complete publication."""
    _metadata(date, note)
    folder = Path(folder)
    files, catalog, data, snapshot, _ = unpack_site(Path(site))
    require(catalog['trust'] == 'publisher', 'Archive requires publisher declarations')
    chains = _chains(folder)
    pending = {}
    for key in catalog['order']:
        chain = chains.get(key, [])
        index_raw = files[f'{key}/evidence.json']
        index = decode(index_raw)
        declaration = files[f'{key}/trust.md'].decode('utf-8')
        require(encode(index) == index_raw, 'Index is not canonical')
        plan = plans[key] if plans is not None else None
        if chain:
            last = chain[-1][1]
            require(plan is not None or 'architecture' not in last, 'Include the architecture for this release')
            if last['index'] == index and last['declaration'] == declaration and last.get('architecture') == plan:
                continue
            require(date >= last['date'], 'Cannot backdate a correction')
            for _, item in chain:
                old = item['index']
                require(index['tag'] != old['tag'] or index['commit'] == old['commit'],
                        'Release tag moved since the earlier publication')
        records = [r for r in data['entries'] if r['project'] == key]
        item = dict(schema=SCHEMA, date=date, note=note, previous=chain[-1][0] if chain else None,
                    index=index, records=records, declaration=declaration, observation=snapshot[key])
        if plan is not None:
            item['architecture'] = plan
        _validate(item, capturing=True)
        raw = encode(item)
        pending[sha(raw)] = raw
    if pending:
        folder.mkdir(parents=True, exist_ok=True)
        # Stage complete entries outside the archive. A hard link only succeeds
        # when the destination is absent, so a collision never replaces history.
        with TemporaryDirectory(dir=folder.parent) as tmp:
            for digest, raw in pending.items():
                staged = Path(tmp)/digest
                staged.write_bytes(raw)
                os.link(staged, folder/(digest+'.json'))
    return list(pending)


def ensure_current(site: Path, folder: Path) -> None:
    """Production gate. Authoring builds may precede capture of a new release."""
    files, catalog, _, _, _ = unpack_site(Path(site))
    require(catalog['trust'] == 'publisher', 'Expected a publisher build')
    chains = _chains(folder)
    report = decode(files['architecture/inventory.json']) if catalog.get('architecture') else None
    expected = {}
    add_archive(expected, folder)
    for name, raw in expected.items():
        if '/claims/' not in name:
            require(files.get(name) == raw, f'Site archive mismatch for {name}')
        else:
            require(name in files, f'Missing historical claim {name}')
    for key in catalog['order']:
        require(key in chains, f'Missing history for {key}')
        item = chains[key][-1][1]
        if report:
            project = report['projects'][key]
            plan = dict(commit=project['release']['commit'], notes=project['notes'], flows=project['flows'])
            require(item.get('architecture') == plan,
                    f'Capture the new {key} architecture and rebuild before deploying')
        require(encode(item['index']) == files[f'{key}/evidence.json'] and
                item['declaration'].encode() == files[f'{key}/trust.md'],
                f'Capture the new {key} publication and rebuild before deploying')


def _page(title, body):
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{escape(title)} · Software evidence</title>
<style>
*{{box-sizing:border-box}}body{{font:16px/1.55 system-ui,sans-serif;color:#182822;margin:0;background:#f6f9f7}}
main{{max-width:910px;margin:auto;padding:36px clamp(16px,4vw,44px) 90px;overflow-wrap:anywhere}}
a{{color:#10614b;text-underline-offset:3px}}nav,footer,small{{font-size:14px;color:#526660}}
h1,h2{{letter-spacing:-.035em;line-height:1.2}}h1{{margin:32px 0 14px;font-size:clamp(29px,5vw,39px)}}
h2{{margin:12px 0;font-size:23px}}p{{color:#42564d}}article{{border:1px solid #d6e3da;padding:clamp(16px,4vw,28px);background:white;margin:24px 0;border-radius:14px}}
ol li{{display:list-item}}li{{padding:9px 0;display:flex;gap:12px;justify-content:space-between;border-top:1px solid #e4ebe7}}ul{{padding:0;list-style:none}}li>a:last-child{{font:13px/1.75 monospace;white-space:nowrap}}
span{{font-weight:600;color:#165a45;background:#e5f4ec;border-radius:5px;padding:4px 8px;margin-right:8px;font-size:13px}}
summary{{cursor:pointer;margin-top:12px;color:#12634b}}code{{font-size:13px}}pre{{overflow:auto;color:white;background:#152823;padding:12px;border-radius:8px}}
svg{{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:2}}summary b{{display:block}}
pre span{{background:none;color:inherit;padding:0;margin:0;font-weight:normal}}pre span:before{{content:attr(data-line);display:inline-block;width:5ch;color:#9cbbb0}}
</style></head><body><main>{body}</main></body></html>'''.encode()


def _archived_claim(record, digest, publication, trust_hash):
    from .render import excerpt
    p = record['release']
    repo = 'https://github.com/' + p['repo']
    question = escape(record['question'])
    snippets = ''.join(excerpt(src, i, repo, p['commit'], record)
                       for i, src in enumerate(record['sources'], 1))
    return _page(record['question'], f'''
<nav><a href="../../../history/index.html#{publication}">← Release history</a> ·
<a href="../../../answers.html">Current questions</a></nav>
<h1>{question}</h1><span>Archived</span>{escape(p['name'])} · {p['tag']}
<p>{escape(record['summary'])}</p><h2>Limits</h2><p>{escape(record['limits'])}</p>
<h2>What to check</h2><p>{escape(record['check'])}</p>
<p><a href="../../records/{digest}.json">Original JSON record</a> ·
<a href="../../../history/declarations/{trust_hash}.md">Archived TRUST.md</a></p>
<small>Record SHA-256</small><br><code>{digest}</code>
<article><h2>Source at {p['tag']}</h2>{snippets}</article>''')


def _corrections(previous, index):
    before = {ref['question_id']: ref for ref in previous['claims']}
    after = {ref['question_id']: ref for ref in index['claims']}
    changes = []
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        if old != new:
            changes.append(dict(question_id=key, question=(new or old)['question'],
                                old=old['digest'] if old else None, new=new['digest'] if new else None))
    return changes


def _architecture_page(item, digest):
    index, plan = item['index'], item['architecture']
    links = {r['question_id']:r['digest'] for r in index['claims']}
    base = f'https://github.com/{index["repo"]}/blob/{index["commit"]}/'
    def step(ident):
        note = plan['notes'][ident]
        path, line = note['path'], note['line']
        href = base + quote(path) + '#L' + str(line)
        text = f'<p><b>{escape(note["label"])}</b><br>{escape(note["description"])}</p>'
        text += f'<a href="{href}"><code>{escape(path)}:{line}</code></a>'
        if note.get('question'):
            record = links[note['question']]
            text += f' · <a href="../../{index["project"]}/claims/{record}/index.html">Related evidence</a>'
        if note.get('test_scope'):
            text += f'<p>Related test · {escape(note["test_scope"])}</p>'
        return '<div>' + text + '</div>'
    name = index['name'] + ' ' + index['tag']
    parts = [f'<nav><a href="../index.html#{digest}">← Release history</a> · '
             f'<a href="../entries/{digest}.json">Original publication JSON</a></nav>',
             f'<h1>{escape(name)} · Code paths</h1>',
             f'<p>Published {item["date"]} · <code>{index["commit"]}</code></p>',
             '<p>These steps describe selected paths in the release source. Each link opens a specific call. '
             'Other branches can behave differently.</p>']
    seen = set()
    for flow in plan['flows']:
        seen.update(flow['steps'])
        parts.append('<article><h2>'+escape(flow['name'])+'</h2><ol>')
        parts.extend('<li>'+step(ident)+'</li>' for ident in flow['steps'])
        parts.append('</ol><p>'+escape(flow['limit'])+'</p></article>')
    other = sorted(set(plan['notes']) - seen)
    if other:
        parts.append('<article><h2>Other documented calls</h2>')
        parts.extend(step(ident) for ident in other)
        parts.append('</article>')
    return _page(name+' · Code paths',''.join(parts))


def _card(row, index):
    key, digest, note = index['project'], row['digest'], escape(row['note'])
    diagram = (f'<p><a href="architecture/{digest}.html">View {row["flows"]} archived code paths</a></p>'
               if 'flows' in row else '')
    earlier = (f' · <a href="#{row["previous"]}">Previous version</a>' if row['previous'] else '')
    corrections = ''
    if row['changes']:
        lines = []
        for change in row['changes']:
            status = 'Added' if not change['old'] else 'Removed' if not change['new'] else 'Updated'
            prior_link = (f' · <a href="../{key}/claims/{change["old"]}/index.html">Previous answer</a>'
                          if change['old'] else '')
            lines.append(f'<p><b>{status}</b> · {escape(change["question"])}{prior_link}</p>')
        corrections = ''.join(lines)
    items = ''.join(f'<li><a href="../{key}/claims/{ref["digest"]}/index.html">{escape(ref["question"])}</a>'
                    f'<a href="../{key}/records/{ref["digest"]}.json">JSON ↗</a></li>'
                    for ref in index['claims'])
    return f'''<article id="{digest}"><span>{row['kind']}</span><small>{row['date']}</small>
<h2>{escape(index['name'])} · {index['tag']}</h2>
<small><a href="https://github.com/{index['repo']}/tree/{index['commit']}">Commit {index['commit'][:12]}</a>{earlier}</small>
<p>{note}</p>{diagram}{corrections}<ul>{items}</ul>
<nav><a href="../{key}/indexes/{row['index_sha256']}.json">Project index</a> ·
<a href="declarations/{row['declaration_sha256']}.md">Archived TRUST.md</a> ·
<a href="entries/{digest}.json">Publication JSON</a></nav>
<details><summary>SHA-256 digests</summary>
<p>Publication<br><code>{digest}</code></p><p>Index<br><code>{row['index_sha256']}</code></p>
<p>TRUST.md<br><code>{row['declaration_sha256']}</code></p></details></article>'''


def _investigation_summary(report):
    """Index a frozen report without reinterpreting it with the current drivers."""
    run = report['execution']
    plan = report['plan']
    require(run['schema']=='software-evidence/investigation-results/1'
            and set(run)=={'schema','origin','checked','platform','python','plan_sha256','results'}
            and run['plan_sha256']==sha(encode(plan)) and re.fullmatch(DIGEST,plan['runner_sha256']),
            'Invalid archived investigation plan')
    projects = {}
    ids = set()
    records = set()
    for key,app in report['projects'].items():
        results, inputs = {}, {}
        drivers = {'portal/investigations.py':plan['runner_sha256']}
        for name,spec in plan['suites'].items():
            if spec['project'] != key:
                continue
            require(app['commit']==spec['commit'], 'Archived suite revision mismatch')
            inputs.update(spec['inputs'])
            drivers.update(spec['drivers'])
            for case in spec['cases']:
                ident = case['id']
                rows = [item for item in app['cases'] if item['id']==ident]
                require(len(rows)==1 and ident not in ids and case['record'] not in records,
                        'Missing or repeated historical investigation')
                row = rows[0]
                location = dict(row['location'])
                require(row['suite']==name and row['outcome']==run['results'][ident]
                        and all(row[k]==v for k,v in case.items() if k!='references')
                        and [{k:r[k] for k in ('path','lines','why')} for r in row['references']]==case['references']
                        and location.pop('id')==case['record']==sha(encode(location))
                        and location['commit']==app['commit'] and location['project']==key,
                        'Archived finding disagrees with its execution or source')
                ids.add(ident)
                records.add(case['record'])
                results[ident]=row['outcome']
        require(len(results)==len(app['cases']), 'Unexpected historical investigation')
        projects[key]=dict(commit=app['commit'],drivers=drivers,inputs=inputs,results=results)
    require(ids==run['results'].keys(), 'Incomplete archived investigations')
    return dict(schema='software-evidence/probes/1',projects=projects,
                **{k:run[k] for k in ('origin','checked','platform','python')})


def _test_history(directory, entries, put):
    """Keep the original report bytes, including the historic driver digests."""
    from .probe_runner import REPO
    require(not directory.is_symlink(),'Unexpected test archive link')
    rows=[]
    if not directory.exists():
        return rows
    indexed={(key,index['commit']):index for _,_,key,_,index in entries}
    seen=set()
    for path in sorted(directory.iterdir()):
        require(path.is_file() and not path.is_symlink() and re.fullmatch(DIGEST+r'\.json',path.name)
                and path.stat().st_size<=262144,'Unexpected test archive file')
        raw=path.read_bytes()
        require(sha(raw)==path.stem,'Changed test report')
        data=decode(raw)
        require(encode(data)==raw,'Noncanonical archived report')
        if data['schema']=='software-evidence/investigations/1':
            data=_investigation_summary(data)
        require(data['schema']=='software-evidence/probes/1'
            and data.keys()=={'schema','origin','checked','platform','python','projects'}
            and data['platform']=='ubuntu-24.04' and re.fullmatch(r'3\.\d+\.\d+',data['python'])
            and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00',data['checked']),
            'Invalid historical test report')
        origin=data['origin']
        require(origin.keys()=={'repo','run','attempt','revision','job'} and origin['repo']==REPO
             and origin['job']=='probes' and re.fullmatch('[a-f0-9]{40}',origin['revision'])
             and all(type(origin[f]) is int and origin[f]>0 for f in ('run','attempt')),
             'Invalid historical workflow')
        identity=origin['run'],origin['attempt']
        require(identity not in seen and set(data['projects'])=={'sshpilot','flickterm'},
                'Duplicate run or missing test project')
        seen.add(identity)
        projects={}
        for key,app in data['projects'].items():
            require(app.keys()=={'commit','inputs','drivers','results'} and (key,app['commit']) in indexed,
                    'Archived tests have no corresponding release')
            index=indexed[key,app['commit']]
            for part in ('inputs','drivers'):
                require(app[part] and all(re.fullmatch(r'[a-zA-Z0-9_./-]+',name) and
                        re.fullmatch(DIGEST,digest) for name,digest in app[part].items()),
                        'Invalid historical test inputs')
            require(app['results'] and all(re.fullmatch(PROJECT,name) and state in ('pass','fail','error')
                for name,state in app['results'].items()),'Invalid historical results')
            projects[key]=dict(tag=index['tag'],commit=app['commit'],results=app['results'])
        put('history/tests/'+path.name,raw)
        rows.append(dict(checked=data['checked'],sha256=path.stem,path='history/tests/'+path.name,
            run=f'https://github.com/{REPO}/actions/runs/{identity[0]}/attempts/{identity[1]}',
            code=f'https://github.com/{REPO}/tree/{origin["revision"]}/probes',projects=projects))
    return sorted(rows,key=lambda x:x['checked'],reverse=True)


def _test_card(run):
    groups=[]
    for key,app in run['projects'].items():
        name={'sshpilot':'SSH Pilot','flickterm':'Flickterm'}[key]
        results=''.join('<li>'+escape(case)+'<b>'+escape(state)+'</b></li>'
                        for case,state in app['results'].items())
        groups.append(f'<h3>{name} {escape(app["tag"])}</h3><ul>{results}</ul>')
    return f'''<article id="{run['sha256']}"><small>{run['checked']} · Linux</small>
{''.join(groups)}
<nav><a href="../{run['path']}">Original test JSON</a> · <a href="{run['run']}">Workflow attempt</a> ·
<a href="{run['code']}">Test drivers</a></nav>
<details><summary>Report SHA-256</summary><code>{run['sha256']}</code></details></article>'''


def add_archive(files: dict[str, bytes], folder: Path) -> None:
    """Restore old content-addressed routes and render a release history."""
    def put(name, raw):
        require(files.setdefault(name, raw) == raw, f'Conflicting archived file {name}')

    entries = []
    for key, series in _chains(folder).items():
        previous = None
        for n, (digest, item) in enumerate(series):
            index, decl = item['index'], item['declaration'].encode()
            h, d = sha(encode(index)), sha(decl)
            kind = 'Release'
            if previous and previous['tag'] == index['tag']:
                kind = 'Declaration update' if index == previous else 'Correction'
                if index == previous and series[n-1][1]['declaration'] == item['declaration']:
                    kind = 'Architecture update'
            changes = _corrections(previous, index) if kind == 'Correction' else []
            previous = index
            row = dict(project=key, date=item['date'], tag=index['tag'], commit=index['commit'], changes=changes,
                       digest=digest, previous=item['previous'], kind=kind, note=item['note'],
                       index_sha256=h, declaration_sha256=d)
            if 'architecture' in item:
                row['flows'] = len(item['architecture']['flows'])
                row['architecture'] = f'history/architecture/{digest}.html'
                put(row['architecture'], shell.wrap(_architecture_page(item, digest), '../../', 'evidence'))
            entries.append((item['date'], n, key, row, index))
            put(f'history/entries/{digest}.json', encode(item))
            put(f'history/declarations/{d}.md', decl)
            put(f'{key}/indexes/{h}.json', encode(index))
            for record in item['records']:
                raw = encode(record)
                rec = sha(raw)
                put(f'{key}/records/{rec}.json', raw)
                html = f'{key}/claims/{rec}/index.html'
                if html not in files:
                    files[html] = shell.wrap(_archived_claim(record, rec, digest, d), '../../../', 'evidence')
    entries.sort(key=lambda item: item[:3], reverse=True)
    tests=_test_history(Path(folder).parent/'probe-history',entries,put)
    put('history/catalog.json', encode(dict(schema=SCHEMA, entries=[x[3] for x in entries],tests=tests)))
    body = '''<nav><a href="../index.html">← Software evidence</a> ·
<a href="catalog.json">History JSON</a></nav><h1>Release history</h1>
<p>Each publication keeps its original records, source revision and declaration.
Corrections appear as new entries. Daily status checks do not change past publications.</p>'''
    if tests:
        body += '<a href="#tests">Archived test results ↓</a>'
    if not entries:
        body += '<p>No archived releases yet.</p>'
    body += ''.join(_card(row, index) for _, _, _, row, index in entries)
    if tests:
        body += '<h2 id="tests">Archived test results</h2><p>Selected workflow attempts are preserved here. The live explorer shows the latest checks.</p>'
        body += ''.join(_test_card(run) for run in tests)
    body += '''<footer>Compare the SHA-256 of a publication’s JSON with a digest saved independently.
A match identifies the same evidence. It cannot establish whether the claims are complete.</footer>'''
    put('history/index.html', shell.wrap(_page('Release history', body), '../', 'evidence'))
