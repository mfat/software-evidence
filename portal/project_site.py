"""Standalone reports and a nested, digest-bound section of the full portal."""
from html import escape
from pathlib import Path

from . import core, projects, project_agent, project_page, project_identity, reader_page, shell
from .core import decode, encode, require, sha

FORMAT='software-evidence/repositories/1'
PREFIX='projects/'


def directory(reports, nested, tests, show_trials=False, observations=None, answers=None, declarations=()):
    link=('<p><a href="../verification/index.html">Can the verifier catch altered evidence?</a> '
          'See the synthetic trials.</p>' if show_trials else '')
    back = '<a href="../index.html">← Software evidence</a>' if nested else 'Software evidence'
    cards=[]
    for key,report in sorted(reports.items()):
        p,s=report['project'],report['snapshot']
        counts=report['release']['counts']
        name,tag=escape(p['name']),escape(p['tag'])
        latest=s['latest_tag']
        notice='' if latest==p['tag'] else (
            ' · Latest release unknown' if not latest else ' · Latest release at last check '+escape(latest))
        changes=sum(map(len,report['changes'].values()))
        revision='local HEAD' if s['branch']=='HEAD' else escape(s['branch'])
        runtime=''
        if 'review' in report:
            runtime=f'<a href="{key}/review.html">Review features and tests →</a>'
        if key in tests:
            c=tests[key]['counts']
            runtime+=(f'<a href="{key}/behavior.html">Behavior tests · {c["pass"]} of {c["cases"]} passed</a>')
        if 'source_path' in report:
            runtime+=f'<a href="{key}/path.html">Follow a value across files</a>'
        if key in declarations:
            runtime+=f'<a href="{key}/trust.md">TRUST.md · No assessments</a>'
        focus = ''
        if observations is not None:
            row = next((r for r in report['release']['calls'] if r['id'] == observations[key]), None)
            require(row and row['observation'], 'Expected a specific observation from the selected release')
            focus = (f'<aside><strong><a href="{key}/question-{row["id"]}.html">'
                     f'{escape(reader_page.question(row))}</a></strong><p>{escape(row["observation"]["claim"])}</p>'
                     f'<a href="{key}/index.html#{row["id"]}">{escape(row["path"])} · line {row["line"]} →</a>'
                     f'<p>{escape(row["observation"]["limit"])}</p></aside>')
            for answer in (answers or {}).get(key, []):
                focus += (f'<p><a href="{key}/answer-{answer["id"]}.html">'
                          f'{escape(answer["question"])}</a></p>')
        cards.append(f"""<article>
<h2><a href="{key}/index.html">{name} <small>{tag}</small></a></h2>
<div class="by">{p['repo']}{notice}</div>
{project_page.runtime_note(project_page.runtime_scope(report, tests.get(key)))}
{project_page.freshness(report)}
<dl><div><dt>Files read</dt><dd>{counts['read']:,}</dd></div>
<div><dt>Detected calls</dt><dd>{counts['calls']:,}</dd></div>
<div><dt>Source matches</dt><dd>{counts['matched']:,}</dd></div>
<div><dt>Unresolved</dt><dd>{counts['unresolved']:,}</dd></div></dl>
<p>{counts['skipped']:,} files skipped · {changes:,} file changes between this tag and {revision}</p>
{focus}<nav><a href="{key}/index.html">Inspect source →</a>{runtime}
<a href="{key}/report.json">Report JSON</a><a href="{key}/agent.json">Agent request</a></nav></article>""")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Repository reports · Software evidence</title><style>
{project_page.FRESHNESS_CSS}
*{{box-sizing:border-box}}body{{background:#f6f8f8;color:#1b3239;margin:0;font:16px/1.55 system-ui,sans-serif}}
main,header{{width:min(920px,92%);margin:auto}}main{{padding:1rem 0 3rem}}header{{padding:1rem 0;border-bottom:1px solid #dae3e4;display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap}}
a{{color:#08695f;font-weight:600;text-underline-offset:4px}}a:hover{{color:#143c77}}a:focus-visible{{outline:3px solid #105f49;outline-offset:3px}}
h1{{letter-spacing:-.04em;font-size:clamp(2rem,5vw,2.7rem);margin:.6rem 0}}h2{{margin:0;font-size:1.42rem}}
small,.by,article p{{color:#506368;font-size:.92rem}}.by{{margin-top:.2rem}}p{{max-width:78ch}}
article{{background:white;border:1px solid #d4dfe1;border-radius:14px;margin:1.4rem 0;padding:clamp(1rem,4vw,1.8rem);overflow-wrap:anywhere}}
dl{{display:grid;grid-template-columns:repeat(4,1fr);gap:1rem;margin:1.35rem 0 .6rem}}dt{{color:#475f66;font-size:.9rem}}dd{{font-size:1.7rem;font-weight:650;margin:0}}
aside{{padding:.9rem 1rem;border-left:3px solid #168075;background:#f0f8f7;border-radius:5px;margin:1rem 0}}aside p{{margin:.35rem 0}}
nav{{border-top:1px solid #dce5e5;padding-top:1rem;display:flex;gap:.65rem 1.4rem;flex-wrap:wrap;font-size:.92rem}}
@media(max-width:620px){{dl{{grid-template-columns:repeat(2,1fr)}}}}</style></head>
<body><header>{back}<a href="catalog.json">Machine-readable catalog</a></header><main><h1>Repository reports</h1>
<p>Inspect a tagged version, compare it with a second revision and check the findings against your own Git clone.
Each project uses the same Python and C scanner. A listing here does not imply endorsement by the project’s maintainers.</p>
<p>Counts below describe the selected tag. An unresolved call lacks a specific source observation.
Source counts describe syntax only. Separate behavior reports show which release functions ran.</p>
{link}{''.join(cards)}
<h2>Check another repository</h2><p>From a copy of the generator, use a fresh directory for your registry and run <code>python3 -m portal projects add OWNER/REPO --registry my-projects --out preview-site</code>.
Review the selected paths before sharing the resulting site. The generator reads public source without running the target application.</p>
</main></body></html>""".encode()


def check_profiles(profiles,projects):
    from . import trust
    require(isinstance(profiles,dict) and profiles and profiles.keys()<=projects.keys(),
            'Expected a nonempty publisher map with registered project IDs')
    for profile in profiles.values():
        trust.validate_profile(profile)


def render(reports, *, nested=False, tests=None, show_trials=False, collection=None, observations=None,
           profiles=None):
    project_identity.replay_options(collection)
    answer_lists = {}
    tests=tests or {}
    require(tests.keys()<=reports.keys(),'Behavior report without corresponding source')
    require(type(reports) is dict and reports, 'Expected at least one repository report')
    if profiles is not None:
        require(not nested,'Configure portable publishers only for standalone sites')
        check_profiles(profiles,reports)
    declarations=profiles or {}
    if observations is not None:
        require(type(observations) is dict and observations.keys() == reports.keys(),
                'Select one release source match per project')
    files={}
    records={}
    # A named collection is only ever published as a section of the combined site.
    inside=nested or collection is not None
    for key,report in sorted(reports.items()):
        projects.validate(report)
        require(report['origin']==next(iter(reports.values()))['origin'],'Mixed workflow origins')
        p=report['project']
        require(key==p['id'],'Wrong project path')
        selected = observations[key] if observations is not None else None
        packet = project_agent.request(report, selected)
        data={'report.json':encode(report),'agent.json':encode(packet)}
        if key in declarations:
            from . import trust
            data['trust.md']=trust.report_declaration(p,data['report.json'],declarations[key])
            trust.check_report_declaration(data['trust.md'],p,data['report.json'],declarations[key])
        if 'source_path' in report:
            from . import path_page
            data['path.json']=encode(report['source_path'])
            data['path.html']=path_page.render(report['source_path'])
        answers=[]
        if key in tests:
            from . import behavior,behavior_page,behavior_agent,project_answer
            require(tests[key]['origin']==report['origin'],'Behavior and source workflow origins differ')
            behavior.unpack(tests[key],report)
            data['behavior.json']=encode(tests[key])
            answers=project_answer.records(tests[key],collection=collection)
            answer_lists[key]=answers
            if answers:
                from . import answer_page
                for record in answers:
                    stem='answer-'+record['id']
                    data[stem+'.json']=encode(record)
                    data[stem+'.html']=answer_page.render(record, collection=collection, history=observations is not None)
            data['behavior.html']=behavior_page.render(tests[key],answers,collection=collection)
            data.update(behavior_agent.public_files(tests[key]))
        if observations is not None:
            from . import onboarding
            call = packet['record']
            require(selected and call and call['observation'], 'Select an explained release call')
            previous = onboarding.checkpoint(collection, p, call, answers)
            data[f'question-{selected}.html'] = reader_page.source(report, call, collection)
            data['history.html'] = reader_page.history(report, call, answers, previous)
        if 'review' in report:
            from . import review_page
            data['review.html']=review_page.render(report,tests.get(key))
        data['index.html']=project_page.render(report,tests.get(key),answers,collection=collection,selected=selected,
                                               declaration=key in declarations)
        for name in data:
            if name.endswith('.html'):
                data[name]=shell.wrap(data[name],'../../' if inside else None,'evidence',top='../index.html')
        files.update({key+'/'+name:b for name,b in data.items()})
        records[key]=dict(project=p, snapshot=report['snapshot'], current_freshness='unknown',
                          runtime_scope=project_page.runtime_scope(report, tests.get(key)),
                          counts=report['release']['counts'],
                          files={name:dict(path=key+'/'+name,sha256=sha(raw)) for name,raw in data.items()})
    files['index.html']=shell.wrap(directory(reports,nested,tests,show_trials,observations,answer_lists,declarations),
                                   '../' if inside else None,'evidence')
    catalog = dict(schema=FORMAT,projects=records)
    if collection is not None:
        catalog['collection'] = collection
    if observations is not None:
        catalog['observations'] = observations
    files['catalog.json']=encode(catalog)
    if not nested:
        files['.nojekyll']=b''
        files['SHA256SUMS']=core.inventory(files)
    return files


def save(root,reports,tests=None,*,collection=None,observations=None,profiles=None):
    return core.write_tree(root,render(reports,tests=tests,collection=collection,observations=observations,
                                       profiles=profiles),FORMAT)


def restore(files, prefix=''):
    catalog=decode(files[prefix+'catalog.json'])
    require(catalog['schema']==FORMAT and type(catalog['projects']) is dict,'Wrong repository catalog')
    reports={}
    for key,row in catalog['projects'].items():
        p=projects.pin(row['project'])
        require(key==p['id'],'Wrong repository identifier')
        raw=files[prefix+key+'/report.json']
        require(sha(raw)==row['files']['report.json']['sha256'],'Report hash mismatch')
        reports[key]=projects.validate(decode(raw))
    return reports


def restore_tests(files,prefix=''):
    records=decode(files[prefix+'catalog.json'])['projects']
    return {key:decode(files[prefix+key+'/behavior.json']) for key,row in records.items()
            if 'behavior.json' in row['files']}


def read_site(root, registry=None,*,with_tests=False,profiles=None,expected=None):
    files=core._read_tree(Path(root),FORMAT)
    if expected is not None:
        require(sha(files['SHA256SUMS'])==expected,'Independent site digest mismatch')
    reports=restore(files)
    if registry is not None:
        require({k:r['project'] for k,r in reports.items()}==registry,
                'Report identities differ from the registry')
    if profiles is not None:
        require(registry is not None,'Supply an independent project registry for declarations')
    require({k for k in reports if k+'/trust.md' in files} == set(profiles or {}),
            'Declaration set differs from the trusted publisher map')
    tests=restore_tests(files)
    catalog=decode(files['catalog.json'])
    # Every supplied declaration must be identical to the independently rendered, validated bytes.
    require(render(reports,tests=tests,collection=catalog.get('collection'),profiles=profiles,
                   observations=catalog.get('observations'))==files,'Repository pages differ from the reports or publisher profiles')
    return (reports,tests) if with_tests else reports


def publish(files,reports,curated,tests=None,*,show_trials=False):
    for k in curated.keys() & reports.keys():
        require(all(curated[k][field]==reports[k]['project'][field] for field in ('name','repo','tag','commit')),
                'Conflicting source and curated project pins')
    added=render(reports,nested=True,tests=tests,show_trials=show_trials)
    files.update({PREFIX+path:raw for path,raw in added.items()})
    return dict(path=PREFIX+'catalog.json',sha256=sha(added['catalog.json']),
                page=PREFIX+'index.html',page_sha256=sha(added['index.html']),order=sorted(reports))
