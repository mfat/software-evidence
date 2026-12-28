"""Keep artifact handling, writing the data branch and Pages replay on different runners."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import sys

from . import agent, agent_gate, agent_queue, automatic, automatic_archive, historical
from .core import BASE, decode, encode, load, require, sha
from .inventory_git import repositories, source_files

ERRORS = agent.ERRORS + (IndexError, OverflowError, SyntaxError)


def origin(env, job):
    require(job in ('gate','archive') and env['GITHUB_JOB']==job,'Wrong publication job')
    run = agent.origin(env, job=job)
    agent.validate_run(run)
    return run


def prepare(env, run, evidence, roots):
    batch = []
    today = datetime.now(timezone.utc).date()
    # A sibling app may fail in either read-only job. Only a same-app pair
    # with both upload digests can reach the independent replay below.
    finished = ('success','failure')
    require(env.get('AUTHOR_RESULT') in finished and env.get('REVIEW_RESULT') in (*finished,'skipped'),
            'Cancelled or unknown upstream job')
    for key in agent.KEYS:
        selected = agent_queue.select(evidence,key,today)
        if not selected:
            continue
        if (env['REVIEW_RESULT'] in finished and env.get('AUTHOR_'+key.upper())
                and env.get('REVIEW_'+key.upper())):
            try:
                item = automatic.issue(*agent_gate.load_pair(key,roots[key],run,evidence,env))
                automatic.validate(item,run)
                batch.append(item)
                continue
            except ERRORS:
                # The fallback is reconstructed from Git, never from an unverified file.
                reason = 'mismatch'
        else:
            reason = 'incomplete'
        context = agent_queue.prepare(selected,roots[key])
        batch.append(automatic.base(key,context['record'],run,today.isoformat(),reason))
    return batch


def require_batch(batch, run):
    require(type(batch) is list and len(batch)<=len(agent.KEYS)
            and len({it['project'] for it in batch})==len(batch),'Bad publication batch')
    for it in batch:
        automatic.validate(it,run)
        require(len(encode(it))<=16384,'Oversized receipt')


def _pins(data):
    return {key:dict(main_sha=app['commit']) for key,app in data['projects'].items()}


def gate(env):
    run = origin(env,'gate')
    data,_ = load()
    evidence = agent_queue.live_queue()
    with repositories(data,_pins(data),fetch=True) as roots:
        batch = prepare(env,run,evidence,roots)
    require_batch(batch,run)
    for item in batch:
        print(item['project'],item['decision'],'receipt sha256',sha(encode(item)),flush=True)
    with open(env['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
        print('batch='+encode(batch).decode().rstrip(),file=output)
        print('digest='+sha(encode(batch)),file=output)
        print('blocked='+str(any(it['decision'] in ('mismatch','incomplete','failed','unknown')
                                 for it in batch)).lower(),file=output)


def archive(env):
    # Only this step has a write credential. No downloaded artifacts or app code here.
    run = origin(env,'archive')
    raw = env['RECEIPTS'].encode()+b'\n'
    require(len(raw)<=32770 and sha(raw)==env['BATCH_DIGEST'],'Wrong gate output')
    batch = decode(raw)
    require(raw==encode(batch),'Unexpected representation')
    require_batch(batch,run)
    if not batch:
        print('No eligible calls.')
        return
    tip = automatic_archive.append_batch(BASE,batch,token=env['HISTORY_TOKEN'])
    print('Archived at',tip)
    with open(env['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as out:
        print('## Automatic evidence\n',file=out)
        for item in batch:
            digest = sha(encode(item))
            print(f"* [{item['project']} · {automatic.status(item)}](https://github.com/{agent.REPO}"
                  f"/blob/{tip}/records/{digest}.json) · {automatic.REASONS[item['decision']]}",file=out)
        print('\nOnly check results and limitations are eligible for publication. '
              'The following Pages run independently replays the measurements before deployment. '
              '[Public history](https://mfat.github.io/software-evidence/automatic/)',file=out)


def replay_all(items, roots, data):
    # Each release has its own Git sources and cache. Never extend the active
    # driver list with an older adapter or rely on receipt hashes alone.
    by_release = {}
    for row in items:
        automatic.validate(row)
        key, commit = row['project'], row['record']['commit']
        require(commit==data['projects'][key]['commit'] or historical.is_frozen(row),
                'Unexpected historical record')
        by_release.setdefault((key,commit),[]).append(row)
    for (key,commit), rows in by_release.items():
        sources = list(source_files(roots[key],commit,key))
        seen = set()
        for row in rows:
            ident = encode({k:row[k] for k in ('record','checks','behavior','driver_sha256','filesha256','decision','tag')})
            if ident not in seen:
                automatic.replay(row,roots[key],sources=sources)
                seen.add(ident)
        print(key,commit,'replayed',len(seen),'distinct measurements or withheld source identities')


def verify_history(env):
    require(env['GITHUB_JOB']=='probes' and env['GITHUB_REPOSITORY']==agent.REPO
            and env['GITHUB_REF']=='refs/heads/main' and env['GITHUB_ACTIONS']=='true','Unexpected Pages job')
    tip, items = automatic_archive.read_archive(BASE)
    data,_ = load()
    require(historical.FROZEN <= {sha(encode(row)) for row in items},'Missing historical receipts')
    pins = _pins(data)
    for key, (_, commit) in historical.RELEASES.items():
        # repositories fetches the current and one additional explicit commit per app.
        pins[key]['main_sha'] = commit
    with repositories(data,pins,fetch=True) as roots:
        replay_all(items,roots,data)
    print('Validated data branch',tip,'records',len(items))
    with open(env['GITHUB_OUTPUT'],'a',encoding='utf-8') as out:
        print('history='+(tip or 'empty'),file=out)


def replay_file(path, repo, expected):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=16384,'Invalid receipt')
    raw = path.read_bytes()
    item = decode(raw)
    require(encode(item)==raw and sha(raw)==expected,'Receipt checksum mismatch')
    result = automatic.replay(item,repo)
    print(item['project'],item['tag'],result,automatic.REASONS[item['decision']])
    for fact in automatic.entry(item,load()[0]['projects'][item['project']])['findings']:
        print(fact)
    print('Only source and recorded observations were checked. Verify workflow provenance separately.')
    return int(result=='withheld')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest='action', required=True)
    for cmd in ('gate','archive','verify-history'):
        actions.add_parser(cmd)
    offline = actions.add_parser('replay')
    offline.add_argument('--receipt',type=Path,required=True)
    offline.add_argument('--git',type=Path,required=True)
    offline.add_argument('--sha256',required=True)
    args = parser.parse_args()
    if args.action=='replay':
        return replay_file(args.receipt,args.git,args.sha256)
    return {'gate':gate,'archive':archive,'verify-history':verify_history}[args.action](os.environ)


if __name__=='__main__':
    try:
        sys.exit(main())
    except ERRORS:
        sys.exit('Automatic evidence check stopped. Inspect the job, release pins, archive and digests.')
