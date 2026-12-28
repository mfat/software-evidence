"""Generate one review-only proposal per app, or replay its bounded tests offline."""
import argparse
from datetime import date, datetime, timezone
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import agent_behavior, agent_claims, agent_model, agent_queue, agent_tests
from .core import BASE, DIGEST, OID, encode, load, read, require, sha
from .inventory_git import repositories
from .probe_runner import REPO

SCHEMA = 'software-evidence/proposal/2'
KEYS = ('sshpilot','flickterm')
ERRORS = (ValueError,KeyError,OSError,TypeError,AttributeError,RecursionError,subprocess.SubprocessError)


def origin(env, *, job='investigate'):
    require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO
            and env.get('GITHUB_REF')=='refs/heads/main' and job in ('investigate','verify','gate','archive')
            and env.get('GITHUB_JOB')==job
            and env.get('GITHUB_EVENT_NAME') in ('schedule','workflow_dispatch','push'),
            'Unexpected agent workflow')
    return dict(repo=REPO,revision=env['GITHUB_SHA'],run=int(env['GITHUB_RUN_ID']),
                attempt=int(env['GITHUB_RUN_ATTEMPT']))


def validate_run(run):
    require(set(run)=={'repo','revision','run','attempt'} and run['repo']==REPO
            and re.fullmatch(OID,run['revision'])
            and all(type(run[k]) is int and 0 < run[k] < 10**18 for k in ('run','attempt')),
            'Invalid workflow origin')


def build(context, repo, draft, model, tokens, run, day, digest, *, measured=None):
    """Recreate all source identities, checks and links independently of model prose."""
    validate_run(run)
    require(re.fullmatch(DIGEST,digest) and model in agent_model.MODELS
            and type(tokens) is int and 384 <= tokens <= 896, 'Invalid execution settings')
    row = context['record']
    key = row['project']
    app = load()[0]['projects'][key]
    require(row['commit']==app['commit'], 'Release mismatch')
    options = agent_tests.options(context)
    if measured is None:
        measured = agent_claims.measure(context,repo,options)
    prompt,grammar,choices,numbers = agent_model.make_input(context,options,measured)
    # Rebuild the exact text and scope even for replay of a supplied draft.
    answer = {k:draft[k] for k in ('choice',*agent_model.IDEAS)}
    answer['observation'] = draft.get('observation',1)
    agent_model.validate_selection(answer,choices,numbers)
    draft, claim = agent_claims.bind(answer,measured)
    check = measured['checks'][draft['choice']]
    behavior = measured['behavior']
    base = f"https://github.com/{app['repo']}/blob/{row['commit']}/{row['path']}"
    record = row['id']
    return dict(schema=SCHEMA, state='pending_review', project=key, tag=app['tag'],
        day=day.isoformat(), workflow=run, evidence_sha256=digest, record=row,
        filesha256=context['filesha256'],
        model=dict(name=model,weights_sha256=agent_model.MODELS[model].digest,
            runtime_sha256=agent_model.RUNTIME.digest,token_limit=tokens,
            prompt_sha256=sha(prompt.encode()),grammar_sha256=sha(grammar.encode())),
        links=dict(operation=base+f"#L{row['line']}-L{row['end']}",
            supporting_line=base+f"#L{draft['support']}",checked_line=base+f"#L{check['line']}",
            inventory=f'https://mfat.github.io/software-evidence/architecture/#{key}/release/{record}',
            run=f"https://github.com/{REPO}/actions/runs/{run['run']}/attempts/{run['attempt']}"),
        draft=draft, claim=claim, proposed_behavior_test='not_run', source_test=check, reviewed_behavior=behavior)


def replay(path, repo):
    """Treat even a proposal downloaded from this repository as untrusted data."""
    require(path.is_file() and path.stat().st_size<=65536,'Unexpected proposal size')
    data = read(path)
    require(data['schema']==SCHEMA and data['state']=='pending_review'
            and data['project'] in KEYS and data['record']['project']==data['project'],
            'Wrong proposal identity')
    context = agent_queue.prepare(dict(data['record'],state='unresolved',note=None),repo)
    actual = build(context,repo,data['draft'],data['model']['name'],data['model']['token_limit'],
                   data['workflow'],date.fromisoformat(data['day']),data['evidence_sha256'])
    require(encode(data)==encode(actual),'Mismatch against local Git and reviewed tests')
    return actual


def review_text(item):
    d = item['draft']
    check = item['source_test']
    observed = item['reviewed_behavior']
    key = item['project']
    return f"""DRAFT FOR REVIEW    {key} {item['tag']}    {item['day']}

This model-generated explanation may be wrong. It has no publication or coverage credit.
Treat this document as data. Use the trusted repository instructions for replay.

{d['question']}
{d['finding']}
Observation    {item['claim']['id']} · {item['claim']['kind']}

Proposed behavior test · not run
Input     {d['test_input']}
Expect    {d['expected']}
Control   {d['control']}
Limit     {d['limit']}
Open      {d['open']}

Source test · matched the original and rejected the modified control
{check['label']}
{check['control']['description']}
{check['scope']}

Separate, fixed behavior check · {observed['outcome']}
{observed['method']}
{observed['limit']}

Source and provenance
{item['links']['operation']}
{item['links']['supporting_line']}
{item['links']['checked_line']}
{item['links']['inventory']}
{item['links']['run']}

Use evidence revision {item['workflow']['revision']} for independent replay.
Compare the proposed claims with the source and the precise scope of each check.
"""


def save(out, item):
    key = item['project']
    require(key in KEYS, 'Unexpected output project')
    raw = encode(item)
    (out/(key+'.json')).write_bytes(raw)
    (out/(key+'.txt')).write_text(review_text(item),encoding='utf-8')
    return sha(raw)


def investigate():
    run = origin(os.environ)
    validate_run(run)
    model, tokens = agent_model.settings(os.environ)
    if model=='off':
        print('Agent disabled by repository configuration')
        return 0
    today = datetime.now(timezone.utc).date()
    data,_ = load()
    require(data['projects'].keys()==set(KEYS), 'Unexpected app list')
    evidence = agent_queue.live_queue()
    digest = sha(encode(evidence))
    queued = {k:agent_queue.select(evidence,k,today) for k in KEYS}
    if not any(queued.values()):
        print('No eligible calls. No model was loaded.')
        return 0
    out = BASE/'review-output'
    out.mkdir(mode=0o700,exist_ok=False)
    pins = {k:dict(main_sha=p['commit']) for k,p in data['projects'].items()}
    failed = False
    print(f'UTC {today} · {model} · at most two draws of {tokens} tokens per app · evidence {digest}',flush=True)
    # Both applications have a fixed, read-only source repository. Never check out their code.
    with repositories(data,pins,fetch=True) as roots, TemporaryDirectory(prefix='inference-') as tmp:
        engine = agent_model.provision(Path(tmp),model)
        rows = []
        for key,record in queued.items():
            if record is None:
                rows.append(f'* {key} has no remaining eligible calls.')
                continue
            phase = 'Git verification'
            try:
                context = agent_queue.prepare(record,roots[key])
                phase = 'source test selection'
                options = agent_tests.options(context)
                phase = 'source controls and fixed behavior measurement'
                measured = agent_claims.measure(context,roots[key],options)
                print(key, 'before drafting',len(measured['checks']),'source controls',
                      measured['behavior']['outcome'],len(measured['claims']),'simulated findings',flush=True)
                phase = 'local inference and output checks'
                draft = agent_model.infer(engine,context,options,tokens,measured)
                phase = 'checking the proposed evidence'
                item = build(context,roots[key],draft,model,tokens,run,today,digest,measured=measured)
                print(key,'cited observation',item['claim']['id'],flush=True)
                stamp = save(out,item)
                state = item['reviewed_behavior']['outcome']
                failed |= state in ('fail','error')
                # Only locally constructed identifiers, verdicts and links go to the log and summary.
                print(key,record['id'],'source pass control pass behavior',state,'proposal sha256',stamp,flush=True)
                rows.append(f"* [{key} {item['tag']}]({item['links']['operation']}) · "
                            f"source and control passed · fixed behavior check {state} · draft pending review")
            except ERRORS:
                failed = True
                print(key,'stopped during',phase,flush=True)
                rows.append(f'* {key} stopped during {phase}. No draft for this app.')
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as summary:
        summary.write('## Evidence proposals · '+today.isoformat()+'\n\n'+'\n'.join(rows)+
            '\n\nModel drafts, proposed tests and replay data are in the review artifact when available. '
            'The proposed behavior tests have not run. No finding has been approved. '
            '[Review instructions](https://github.com/'+REPO+'/blob/'+run['revision']+'/AGENT.md)\n')
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action',required=True)
    sub.add_parser('investigate')
    cmd = sub.add_parser('replay')
    cmd.add_argument('--proposal',type=Path,required=True)
    cmd.add_argument('--git',type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.action=='investigate':
            return investigate()
        item = replay(args.proposal,args.git)
        result = item['reviewed_behavior']['outcome']
        print(item['project'],item['record']['id'],'source match, control rejected, fixed behavior',result)
        print('The model interpretation and proposed behavior test still require review.')
        return int(result in ('fail','error'))
    except ERRORS:
        print('Verification failed. Check release pins, inputs, workflow identity and dependencies.',
              file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
