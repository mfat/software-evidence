"""The repository report commands work without any application-specific evidence."""
import json
from pathlib import Path

from . import review, projects, project_site, project_agent, project_paths, project_identity as identity
from .core import DATA, encode, decode, read, require, sha


def parser(actions):
    cli=actions.add_parser('projects',help='Register, scan and verify public repositories')
    commands=cli.add_subparsers(dest='operation',required=True)
    add=commands.add_parser('add',help='Create one configuration without changing any source')
    add.add_argument('repo',metavar='OWNER/REPO')
    add.add_argument('--name')
    add.add_argument('--id')
    add.add_argument('--tag',help='Defaults to the latest published GitHub release')
    add.add_argument('--root',action='append',help='Relative path to include, repeatable. Defaults to the repository root')
    add.add_argument('--git',type=Path,help='Register a tag from this local clone without contacting GitHub')
    add.add_argument('--out',type=Path,help='Also build this single report in a new directory')
    build=commands.add_parser('build',help='Build a standalone site for all configured projects')
    build.add_argument('--out',type=Path,required=True)
    build.add_argument('--observations', type=Path, help='Highlight one selected release call per project by ID')
    source=build.add_mutually_exclusive_group(required=True)
    source.add_argument('--fetch',action='store_true',help='Fetch public GitHub source and metadata')
    source.add_argument('--git',action='append',metavar='ID=PATH',help='Repeat with one existing clone per project')
    check=commands.add_parser('check',help='Validate a standalone site against its registry')
    check.add_argument('--site',type=Path,required=True)
    check.add_argument('--replay',action='store_true',help='Repeat every scan using Git')
    check.add_argument('--expected',help='Independent SHA-256 of SHA256SUMS')
    check.add_argument('--git',action='append',metavar='ID=PATH',help='With --replay, use one local clone per project')
    for p in (build,check):
        p.add_argument('--reviews',type=Path,help='Trusted goals, criteria and design rules by project ID')
        p.add_argument('--artifacts',type=Path,help='Commit-bound coverage, SARIF, jobs and component receipts')
        p.add_argument('--profiles',type=Path,help='Opt in to TRUST.md with a trusted JSON map of project IDs to publishers')
        p.add_argument('--paths',type=Path,help='Directory of cross-file questions bound to registered releases')
        p.add_argument('--actions',action='store_true',help='Bind source reports to this GitHub Actions attempt')
        p.add_argument('--with-behavior',action='store_true',help='Check two matching Actions results')
        p.add_argument('--plans',type=Path,default=DATA/'behavior')
    build.add_argument('--local-results',type=Path,help='Include local behavior reports named ID.json')
    for p in (add,build,check):
        p.add_argument('--registry',type=Path,default=DATA/'projects')
    trace=commands.add_parser('trace',help='Trace one Python parameter to one argument in a local Git commit')
    trace.add_argument('--git',type=Path,required=True)
    trace.add_argument('--repo',metavar='OWNER/REPO',required=True,help='Public name for source citations')
    trace.add_argument('--commit',required=True,help='Full Git commit ID')
    trace.add_argument('--root',default='.',help='Python import root relative to the repository')
    trace.add_argument('--query',type=Path,required=True,help='JSON parameter, use and argument locations')
    verify=commands.add_parser('verify',help='Reproduce both revisions or one call from a clone')
    verify.add_argument('--git',type=Path,required=True)
    verify.add_argument('--project',required=True)
    verify.add_argument('--registry',type=Path,help='Also require the exact registered release and roots')
    answer=commands.add_parser('verify-answer',help='Recheck a tagged function in Docker using a trusted plan')
    answer.add_argument('--project',required=True)
    answer.add_argument('--git',type=Path,required=True)
    answer.add_argument('--id',required=True,help='Full answer ID')
    answer.add_argument('--registry',type=Path,default=DATA/'projects')
    answer.add_argument('--plans',type=Path,default=DATA/'behavior')
    answer.add_argument('--report',type=Path,required=True,help='Downloaded answer JSON')
    answer.add_argument('--html',type=Path,help='Also write an offline verification receipt to a new file')
    answer.add_argument('--expected',help='Independent SHA-256 of the downloaded file')
    export=commands.add_parser('request',help='Prepare a source-only request for any agent')
    path=commands.add_parser('verify-path',help='Reproduce a selected Python path and compare its dependencies')
    path.add_argument('--project',required=True)
    path.add_argument('--git',type=Path,required=True)
    path.add_argument('--registry',type=Path,default=DATA/'projects')
    path.add_argument('--paths',type=Path,default=DATA/'paths')
    path.add_argument('--report',type=Path,required=True)
    path.add_argument('--expected',help='Independent SHA-256 of path.json')
    for p in (verify,answer,path):
        p.add_argument('--publication',metavar='OWNER/REPO@RUN.ATTEMPT',help='Require this hosted publication')
    for p in (export,verify):
        p.add_argument('--id',help='Full source call ID')
    reply=commands.add_parser('proposal',help='Check a local proposal against the exact request')
    reply.add_argument('--request',type=Path,required=True)
    reply.add_argument('--response',type=Path,required=True)
    for p in (verify,export,reply):
        p.add_argument('--report',type=Path,required=True)
        p.add_argument('--expected',help='Independent SHA-256 of report.json')
    for p in (export,reply):
        p.add_argument('--out',type=Path,required=True)


def _write(path,raw):
    with path.open('xb') as out:
        out.write(raw)
    return dict(file=str(path),sha256=sha(raw))


def _clones(pins,locations):
    clones={}
    for location in locations:
        key,_,value=location.partition('=')
        require(key in pins and key not in clones and value, 'Use --git ID=PATH for each project')
        clones[key]=Path(value)
    require(pins.keys()==clones.keys(),'Supply exactly one clone per project')
    return clones


def _profiles(args,pins):
    if args.profiles is None:
        return None
    profiles=read(args.profiles)
    project_site.check_profiles(profiles,pins)
    return profiles


def _load_report(args):
    raw=args.report.read_bytes()
    if args.expected is not None:
        require(args.expected==sha(raw),'Independent report hash mismatch')
    report=decode(raw)
    require(raw==encode(report),'Use the original canonical report')
    return projects.validate(report)


def _build(pins,clones,out,tests=None,origin=None,paths=None,*,collection=None,observations=None,profiles=None,reviews=None,artifacts=None):
    selections = project_paths.selections(pins, paths)
    reports={}
    for key,p in sorted(pins.items()):
        local=clones.get(key)
        s=projects.observe(p,local)
        # Retain the frozen, minimal onboarding collection when publishing selected questions.
        policy = None if collection=='onboarding' and not reviews and artifacts is None else (reviews or {}).get(key,{})
        report=reports[key]=projects.collect(p,s,local,origin=origin,selection=selections.get(key),
                                              review_profile=policy,artifacts=artifacts)
        if 'source_path' in report:
            record=report['source_path']
            print(key,'path',record['result'],record['operation']['name'],record['review']['state'],
                  sha(encode(record)),flush=True)
        print(key,p['tag'],p['commit'],report['release']['counts'],flush=True)
        print(key,s['branch'],s['commit'],report['branch']['counts'],flush=True)
    review.check_inputs(reports,reviews or {},artifacts)
    return project_site.save(out,reports,tests,collection=collection,observations=observations,profiles=profiles)


def _verify(args,checks):
    if args.operation=='verify-answer':
        from . import behavior, project_answer
        checks.reason='plan_unavailable'
        checks.error='Missing or invalid local registration or approved plan'
        pins=projects.registry(args.registry)
        plans=behavior.plans(pins,args.plans)
        plan=plans[args.project]
        checks.reason,checks.error='file_unavailable','Expected a small answer record and a full ID'
        return project_answer.verify(args.report,args.id,pins[args.project],plan,
                                     args.git,checks=checks,collection=identity.collection_name(args.registry,args.plans))
    raw=args.report.read_bytes()
    checks.digest(raw)
    report=decode(raw)
    require(raw==encode(report),'Use the original canonical report')
    registration=None
    if args.registry is not None:
        checks.error='Missing or invalid local registration'
        registration=projects.registry(args.registry)[args.project]
    else:
        checks.summary['registry']='not_supplied'
    checks.error='Check record format, generator files and project'
    return projects.verify(report,args.project,args.git,args.id,checks=checks,registration=registration)


def main(args):
    op=args.operation
    if op=='add':
        p=projects.register(args.repo,name=args.name,ident=args.id,tag=args.tag,roots=args.root,local=args.git)
        target=args.registry/(p['id']+'.json')
        require(not target.exists() and not target.is_symlink(),'Project already exists. Inspect the pin before changing it.')
        result={'project':p}
        if args.out:
            require(not args.out.exists() and not args.out.is_symlink(), 'Choose a new preview directory')
            result['manifest_sha256']=_build({p['id']:p},{p['id']:args.git},args.out)
        args.registry.mkdir(parents=True,exist_ok=True)
        result.update(_write(target,(json.dumps(p,indent=2,ensure_ascii=False)+'\n').encode()))
    elif op=='trace':
        from . import path_report
        result=path_report.coordinates(path_report.report(
            args.git,args.repo,args.commit,args.root,read(args.query)))
    elif op=='verify-path':
        return identity.verify_cli(args,project_paths.verify,behavioral=False)
    elif op in ('verify','verify-answer'):
        return identity.verify_cli(args,_verify,behavioral=op=='verify-answer')
    elif op=='build':
        pins=projects.registry(args.registry)
        clones={} if args.fetch else _clones(pins,args.git)
        from . import behavior
        require(not (args.with_behavior and args.local_results),'Choose one source of test results')
        where=identity.origin() if args.actions or args.with_behavior else None
        identity.check_revision(where)
        tests={}
        if args.with_behavior:
            tests=behavior.hosted(pins,args.plans)
        elif args.local_results:
            for k,plan in behavior.plans(pins,args.plans).items():
                saved=read(args.local_results/(k+'.json'))
                require(saved['origin'] is None,'Expected local behavior results')
                behavior.unpack(saved,plan=plan)
                tests[k]=saved
        result=dict(manifest_sha256=_build(pins,clones,args.out,tests,where,args.paths,
                    collection=identity.collection_name(args.registry,args.plans),
                    observations=read(args.observations) if args.observations else None,
                    profiles=_profiles(args,pins),reviews=review.profiles(pins,args.registry,args.reviews),
                    artifacts=args.artifacts))
    elif op=='check':
        pins=projects.registry(args.registry)
        require(not args.git or args.replay,'Use --git with --replay')
        clones=_clones(pins,args.git) if args.git else {}
        profiles=_profiles(args,pins)
        reports,tests=project_site.read_site(args.site,pins,with_tests=True,profiles=profiles,expected=args.expected)
        trusted=review.profiles(pins,args.registry,args.reviews)
        imported=review.check_inputs(reports,trusted,args.artifacts)
        paths={k:r['source_path']['selection'] for k,r in reports.items() if 'source_path' in r}
        if args.paths is not None:
            require(paths==project_paths.selections(pins,args.paths),'Missing or changed path selections')
        if args.actions or args.with_behavior:
            where=identity.origin()
            identity.check_revision(where)
            require(all(r['origin']==where for r in reports.values()),'Wrong source workflow attempt')
        if args.with_behavior:
            from . import behavior
            require(tests==behavior.hosted(pins,args.plans),'Behavior test replay mismatch')
        result=dict(site='match',git='not_run',projects=sorted(reports))
        if trusted:
            result['review_profiles']=dict(status='matched_inputs',projects=sorted(trusted))
        if imported:
            result['review_artifacts']=dict(status='matched_inputs',bindings=imported)
        if profiles:
            result['declarations']=dict(projects=sorted(profiles),reference_validator='pass',
                publisher='match',urls='match',report_digests='match',assessments=0)
        if args.expected is not None:
            result['manifest_pin']='match'
        if tests:
            result['behavior']={k:dict(verification=r['verification'],counts=r['counts'],
                publisher_worker_agreement='match' if args.with_behavior else 'not_checked')
                for k,r in tests.items()}
        if args.replay:
            result['verified']=[projects.verify(report,k,clones.get(k)) for k,report in reports.items()]
            result['git']='match'
    else:
        report=_load_report(args)
        if op=='request':
            result=_write(args.out,encode(project_agent.request(report,args.id)))
        elif op=='proposal':
            raw=args.request.read_bytes()
            packet=decode(raw)
            require(raw==encode(packet),'Use the original request file')
            draft=project_agent.check(report,packet,read(args.response))
            saved=_write(args.out,encode(draft))
            result=dict(sha256=saved['sha256'],state=draft['state'],publication=draft['publication'])
        else:
            raise ValueError('Unknown project command')
    print(json.dumps(result,indent=2))
    return 0
