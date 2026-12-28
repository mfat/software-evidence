"""Review plans before running. Reports and agent replies are never an execution allowlist."""
import json
import os
from pathlib import Path
import subprocess
from . import projects, behavior
from .core import DATA, decode, encode, read, require, sha


def parser(actions):
    cli=actions.add_parser('behavior',help='Plan, run and verify opt-in Python function tests')
    ops=cli.add_subparsers(dest='operation',required=True)
    plan=ops.add_parser('plan',help='Discover supported release functions without executing them')
    plan.add_argument('--only',action='append',metavar='PATH:FUNCTION',help='Restrict to selected candidates')
    run=ops.add_parser('run',help='Execute a reviewed plan in disposable containers')
    run.add_argument('--reverse',action='store_true')
    verify=ops.add_parser('verify',help='Replay against a trusted plan and compare a saved report')
    verify.add_argument('--report',type=Path,required=True)
    verify.add_argument('--expected',help='Optional independent SHA-256 of the report bytes')
    ci=ops.add_parser('actions',help='Run approved plans in a read-only workflow job')
    for command in (run,verify,ci):
        command.add_argument('--plans',type=Path,default=DATA/'behavior')
    for command in (plan,run,verify,ci):
        command.add_argument('--registry',type=Path,default=DATA/'projects')
    for command in (plan,run,verify):
        command.add_argument('--project',required=True)
        command.add_argument('--git',type=Path,required=True)
    for command in (plan,run):
        command.add_argument('--out',type=Path,required=True)


def actions(pins,directory):
    job=os.environ['GITHUB_JOB']
    require(job in ('behavior','behavior-replay'),'Wrong workflow job')
    where=behavior.origin()
    records=behavior.plans(pins,directory)
    reverse=job=='behavior-replay'
    raw=encode(behavior.receipt(records,where,reverse))
    require(len(raw)<60000,'Behavior receipt is too large for the workflow')
    print('Behavior tests SHA-256',sha(raw))
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
        if reverse:
            print('digest='+sha(raw),file=output)
        else:
            output.write('receipt='+raw.decode())
    return 0


def main(args):
    try:
        return _run(args)
    except subprocess.SubprocessError as exc:
        raise ValueError('Docker build or isolated execution failed. No results were accepted.') from exc


def _run(args):
    pins=projects.registry(args.registry)
    if args.operation=='actions':
        return actions(pins,args.plans)
    require(args.project in pins,'Unknown project')
    key=args.project
    p=pins[key]
    if args.operation!='verify':
        require(not args.out.exists() and not args.out.is_symlink(),'Choose a new output file')
    if args.operation=='plan':
        plan=behavior.discover(p,behavior.release_files(p,args.git),args.only)
        with args.out.open('x',encoding='utf-8') as f:
            f.write(json.dumps(plan,indent=2,ensure_ascii=False)+'\n')
        print('Review',len(plan['targets']),'function selections before running. No tests executed.')
        print('Canonical plan SHA-256',sha(encode(plan)))
        return 0
    plan=behavior.plans(pins,args.plans)[key]
    if args.operation=='verify':
        raw=args.report.read_bytes()
        require(args.expected is None or args.expected==sha(raw),'Wrong report digest')
        saved=decode(raw)
        require(encode(saved)==raw,'Expected a canonical behavior report')
        expected=behavior.unpack(saved,plan=plan)
        actual=behavior.execute(plan,p,args.git,reverse=True)
        require(encode(expected)==encode(actual),'Local results differ from the report')
        print('Reproduced',key,p['tag'],saved['counts'])
        return 0
    result=behavior.execute(plan,p,args.git,args.reverse)
    measured=behavior.report(plan,result)
    with args.out.open('xb') as f:
        f.write(encode(measured))
    print(key,p['tag'],measured['counts'])
    print('Behavior report SHA-256',sha(encode(measured)))
    return int(bool(measured['counts']['fail'] or measured['counts']['error']))
