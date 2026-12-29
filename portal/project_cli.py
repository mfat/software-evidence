"""The repository report commands work without any application-specific evidence."""
import json
import subprocess
from pathlib import Path

from . import projects, project_site, project_agent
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
    source=build.add_mutually_exclusive_group(required=True)
    source.add_argument('--fetch',action='store_true',help='Fetch public GitHub source and metadata')
    source.add_argument('--git',action='append',metavar='ID=PATH',help='Repeat with one existing clone per project')
    check=commands.add_parser('check',help='Validate a standalone site against its registry')
    check.add_argument('--site',type=Path,required=True)
    check.add_argument('--replay',action='store_true',help='Fetch the same public commits and repeat every scan')
    for p in (build,check):
        p.add_argument('--with-behavior',action='store_true',help='Check two matching Actions results')
        p.add_argument('--plans',type=Path,default=DATA/'behavior')
    build.add_argument('--local-results',type=Path,help='Include local behavior reports named ID.json')
    for p in (add,build,check):
        p.add_argument('--registry',type=Path,default=DATA/'projects')
    verify=commands.add_parser('verify',help='Reproduce both revisions or one call from a clone')
    verify.add_argument('--git',type=Path,required=True)
    verify.add_argument('--project',required=True)
    answer=commands.add_parser('verify-answer',help='Recheck a tagged function in Docker using a trusted plan')
    answer.add_argument('--project',required=True)
    answer.add_argument('--git',type=Path,required=True)
    answer.add_argument('--id',required=True,help='Full answer ID')
    answer.add_argument('--registry',type=Path,default=DATA/'projects')
    answer.add_argument('--plans',type=Path,default=DATA/'behavior')
    answer.add_argument('--report',type=Path,required=True,help='Downloaded answer JSON')
    answer.add_argument('--expected',help='Independent SHA-256 of the downloaded file')
    export=commands.add_parser('request',help='Prepare a source-only request for any agent')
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


def _load_report(args):
    raw=args.report.read_bytes()
    if args.expected is not None:
        require(args.expected==sha(raw),'Independent report hash mismatch')
    report=decode(raw)
    require(raw==encode(report),'Use the original canonical report')
    return projects.validate(report)


def _build(pins,clones,out,tests=None):
    reports={}
    for key,p in sorted(pins.items()):
        local=clones.get(key)
        s=projects.observe(p,local)
        report=reports[key]=projects.collect(p,s,local)
        print(key,p['tag'],p['commit'],report['release']['counts'],flush=True)
        print(key,s['branch'],s['commit'],report['branch']['counts'],flush=True)
    return project_site.save(out,reports,tests)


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
    elif op=='verify-answer':
        from . import behavior, project_answer
        pins=projects.registry(args.registry)
        plans=behavior.plans(pins,args.plans)
        require(args.project in plans,'Missing approved plan for this project')
        try:
            result=project_answer.verify(args.report,args.id,pins[args.project],
                                         plans[args.project],args.git,args.expected)
        except subprocess.SubprocessError as exc:
            raise ValueError('Isolated replay failed. No answer was verified.') from exc
    elif op=='build':
        pins=projects.registry(args.registry)
        clones={} if args.fetch else _clones(pins,args.git)
        from . import behavior
        require(not (args.with_behavior and args.local_results),'Choose one source of test results')
        tests={}
        if args.with_behavior:
            tests=behavior.hosted(pins,args.plans)
        elif args.local_results:
            for k,plan in behavior.plans(pins,args.plans).items():
                saved=read(args.local_results/(k+'.json'))
                require(saved['origin'] is None,'Expected local behavior results')
                behavior.unpack(saved,plan=plan)
                tests[k]=saved
        result=dict(manifest_sha256=_build(pins,clones,args.out,tests))
    elif op=='check':
        pins=projects.registry(args.registry)
        reports,tests=project_site.read_site(args.site,pins,with_tests=True)
        if args.with_behavior:
            from . import behavior
            require(tests==behavior.hosted(pins,args.plans),'Behavior test replay mismatch')
        result=dict(site='match',git='not_run',projects=sorted(reports))
        if args.replay:
            result['verified']=[projects.verify(report,k) for k,report in reports.items()]
            result['git']='match'
    else:
        report=_load_report(args)
        if op=='verify':
            result=projects.verify(report,args.project,args.git,args.id)
        elif op=='request':
            result=_write(args.out,encode(project_agent.request(report,args.id)))
        elif op=='proposal':
            raw=args.request.read_bytes()
            packet=decode(raw)
            require(raw==encode(packet),'Use the original request file')
            draft=project_agent.check(report,packet,read(args.response))
            result=dict(_write(args.out,encode(draft)),state=draft['state'],publication=draft['publication'])
        else:
            raise ValueError('Unknown project command')
    print(json.dumps(result,indent=2))
    return 0
