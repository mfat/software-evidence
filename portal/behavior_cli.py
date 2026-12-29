"""Review plans before running. Reports and agent replies are never an execution allowlist."""
import json
import os
from pathlib import Path
import subprocess
from . import projects, behavior, behavior_agent as agent, project_identity as identity
from .core import DATA, decode, encode, read, require, sha


def parser(actions):
    cli=actions.add_parser('behavior',help='Plan, run and verify opt-in Python function tests')
    ops=cli.add_subparsers(dest='operation',required=True)
    candidates=ops.add_parser('candidates',help='List compatible single-string functions without running them')
    request=ops.add_parser('request',help='Prepare one pinned behavior question for any agent')
    request.add_argument('--target',required=True,metavar='PATH:FUNCTION')
    propose=ops.add_parser('propose',help='Validate a data-only reply and save an unexecuted review draft')
    propose.add_argument('--request',type=Path,required=True)
    propose.add_argument('--reply',type=Path,required=True)
    plan=ops.add_parser('plan',help='Discover supported release functions without executing them')
    plan.add_argument('--only',action='append',metavar='PATH:FUNCTION',help='Restrict to selected candidates')
    plan.add_argument('--proposal',type=Path,action='append',default=[],metavar='DRAFT',
                      help='Include a reviewed set of paired predictions, repeatable')
    plan.add_argument('--examples-only',action='store_true',help='Exclude all built-in templates')
    run=ops.add_parser('run',help='Execute a reviewed plan in disposable containers')
    run.add_argument('--reverse',action='store_true')
    verify=ops.add_parser('verify',help='Replay against a trusted plan and compare a saved report')
    verify.add_argument('--report',type=Path,required=True)
    verify.add_argument('--expected',help='Optional independent SHA-256 of the report bytes')
    verify.add_argument('--publication',metavar='OWNER/REPO@RUN.ATTEMPT',help='Require this hosted publication')
    ci=ops.add_parser('actions',help='Run approved plans in a read-only workflow job')
    for command in (run,verify,ci):
        command.add_argument('--plans',type=Path,default=DATA/'behavior')
    for command in (candidates,request,propose,plan,run,verify,ci):
        command.add_argument('--registry',type=Path,default=DATA/'projects')
    for command in (candidates,request,propose,plan,run,verify):
        command.add_argument('--project',required=True)
        command.add_argument('--git',type=Path,required=True)
    for command in (request,propose,plan,run):
        command.add_argument('--out',type=Path,required=True)


def actions(pins,directory):
    job=os.environ['GITHUB_JOB']
    require(job in ('behavior','behavior-replay'),'Wrong workflow job')
    where=behavior.origin()
    identity.check_revision(where)
    records=behavior.plans(pins,directory)
    reverse=job=='behavior-replay'
    receipt=behavior.receipt(records,where,reverse)
    observed=identity.now()
    raw=encode(receipt)
    require(len(raw)<60000,'Behavior receipt is too large for the workflow')
    print('Behavior tests SHA-256',sha(raw))
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
        if reverse:
            print('digest='+sha(raw),file=output)
        else:
            envelope=encode(dict(observed_at=observed,receipt=receipt))
            output.write('receipt='+envelope.decode())
            for key,plan in records.items():
                report=behavior.report(plan,receipt['projects'][key],where,observed_at=observed)
                print('Behavior report SHA-256',key,sha(encode(report)),flush=True)
    return 0


def _verify(args,checks):
    raw=args.report.read_bytes()
    checks.digest(raw)
    saved=decode(raw)
    require(encode(saved)==raw,'Expected a canonical behavior report')
    pins=projects.registry(args.registry)
    p=pins[args.project]
    plan=behavior.plans(pins,args.plans)[args.project]
    expected=behavior.unpack(saved,plan=plan)
    checks.bind(saved)
    actual=behavior.execute(plan,p,args.git,reverse=True,checks=checks)
    checks.compare(encode(expected)==encode(actual))
    require(checks.states['behavioral_replay']=='match',checks.error)
    return dict(project=args.project,counts=saved['counts'])


def main(args):
    if args.operation=='verify':
        return identity.verify_cli(args,_verify,behavioral=True)
    try:
        return _run(args)
    except subprocess.SubprocessError as exc:
        raise ValueError('Docker build or isolated execution failed. No results were accepted.') from exc


def _document(path,*,canonical=False):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=65536,
            'Use a small regular file for a request, reply or draft')
    raw=path.read_bytes()
    doc=decode(raw)
    require(type(doc) is dict and (not canonical or encode(doc)==raw),'Expected the original request file')
    return doc


def _run(args):
    pins=projects.registry(args.registry)
    if args.operation=='actions':
        return actions(pins,args.plans)
    require(args.project in pins,'Unknown project')
    key=args.project
    p=pins[key]
    if args.operation=='candidates':
        targets=behavior.candidates(p,behavior.release_files(p,args.git))
        print(json.dumps(dict(project=p,targets=[dict(selector=t['path']+':'+t['function'],
              line=t['line'],end=t['end'],span_sha256=t['span_sha256']) for t in targets]),indent=2))
        return 0
    require(not args.out.exists() and not args.out.is_symlink(),'Choose a new output file')
    if args.operation in ('request','propose'):
        if args.operation=='request':
            label=args.target
        else:
            packet=_document(args.request,canonical=True)
            label=packet['target']['path']+':'+packet['target']['function']
        target=behavior.chosen(p,behavior.release_files(p,args.git),label)
        if args.operation=='request':
            doc=agent.request(p,target)
            raw=encode(doc)
            print('Request SHA-256',sha(raw))
        else:
            doc=agent.draft(p,target,packet,_document(args.reply))
            raw=(json.dumps(doc,indent=2,ensure_ascii=False)+'\n').encode()
            print('Pending review. No cases executed or adopted.')
            print('Canonical reply SHA-256',doc['target']['proposal']['reply_sha256'])
        with args.out.open('xb') as f:
            f.write(raw)
        return 0
    if args.operation=='plan':
        require(len(args.proposal)<=behavior.LIMIT,'Too many proposals')
        plan=behavior.discover(p,behavior.release_files(p,args.git),args.only,
                               drafts=[_document(path) for path in args.proposal],
                               examples_only=args.examples_only)
        with args.out.open('x',encoding='utf-8') as f:
            f.write(json.dumps(plan,indent=2,ensure_ascii=False)+'\n')
        print('Review',len(plan['targets']),'function selections before running. No tests executed.')
        print('Canonical plan SHA-256',sha(encode(plan)))
        return 0
    plan=behavior.plans(pins,args.plans)[key]
    result=behavior.execute(plan,p,args.git,args.reverse)
    measured=behavior.report(plan,result)
    with args.out.open('xb') as f:
        f.write(encode(measured))
    print(key,p['tag'],measured['counts'])
    print('Behavior report SHA-256',sha(encode(measured)))
    return int(bool(measured['counts']['fail'] or measured['counts']['error']))
