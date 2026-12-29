"""Check published answer files from an independent checkout and fresh bare tag clones."""
from http.client import HTTPException
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from urllib.request import ProxyHandler, build_opener

from portal import behavior, behavior_agent, inventory_git as git, projects, refresh
from portal.core import BASE, DATA, DIGEST, PROJECT, decode, encode, require, sha


SITE='https://mfat.github.io/software-evidence/'
ANSWER=re.compile(rf'projects/({PROJECT})/answer-({DIGEST})\.(json|html)')
MAX_BYTES=1024**2


def selected(manifest):
    """Only trust the paths and hashes passed directly from this run's build job."""
    entries={}
    for line in manifest.splitlines():
        if '/answer-' not in line:
            continue
        digest,_,path=line.partition('  ')
        match=ANSWER.fullmatch(path)
        require(match and re.fullmatch(DIGEST,digest),'Malformed answer fingerprint')
        key,ident,extension=match.groups()
        entry=entries.setdefault(key,{}).setdefault(ident,{})
        require(extension not in entry,'Duplicate answer fingerprint')
        entry[extension]=digest
    for items in entries.values():
        require(all(set(row)=={'html','json'} for row in items.values()),'Missing answer fingerprint')
    return entries


def download(path,digest,where,*,path_file=False):
    if path_file:
        require(re.fullmatch(rf'projects/{PROJECT}/path\.(json|html)',path),'Unexpected path file')
    else:
        require(ANSWER.fullmatch(path) and path.endswith('.json'),'Unexpected answer path')
    opener=build_opener(ProxyHandler({}),refresh._NoRedirect())
    for attempt in range(1,4):
        url=SITE+path+f"?run={where['run']}-{where['attempt']}-{attempt}"
        try:
            with opener.open(url,timeout=15) as response:
                raw=response.read(MAX_BYTES+1)
            if len(raw)<=MAX_BYTES and sha(raw)==digest:
                return raw
        except (OSError,HTTPException):
            pass
        if attempt<3:
            sleep(3)
    kind='path file' if path_file else 'answer'
    raise ValueError(f'Published {kind} unavailable or digest mismatch')


def clone_tag(root,project):
    """The remote and ref come exclusively from the checked-in registration."""
    projects.pin(project)
    root.mkdir()
    ref='refs/tags/'+project['tag']
    git._git(root,'init','--bare','--template=','--object-format=sha1','-q')
    git._git(root,'fetch','--depth=1','--no-tags','--no-recurse-submodules',
             '--no-write-fetch-head','--no-auto-maintenance',
             'https://github.com/'+project['repo']+'.git',ref+':'+ref,fetch=True)
    require(projects.local_tag(root,project['tag'])==project['commit'],'Release tag moved')


def check_file(report,clone,key,ident,digest,where):
    # Do not interpret any command, program, file path or option from the downloaded JSON.
    command=[sys.executable,'-B','-m','portal','projects','verify-answer',
             '--project',key,'--report',str(report),'--git',str(clone),
             '--id',ident,'--expected',digest,
             '--publication',f"{where['repo']}@{where['run']}.{where['attempt']}"]
    result=subprocess.run(command,cwd=BASE,stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL,check=True,timeout=420)
    verdict=decode(result.stdout)
    require(verdict['id']==ident and verdict['project']==key and verdict['sha256']==digest
            and verdict['source']=='match' and verdict['independent_digest']=='match'
            and verdict['replay']=='match','Answer replay did not match')
    require(verdict['status'] in ('supported','failed','error'),'Unexpected expectation status')
    require(verdict['publication_check']=='match' and verdict['origin']==where
            and verdict['verification']==dict(internal_consistency='match',independent_digest='match',
                source_replay='match',behavioral_replay='match',expectation=verdict['status']),
            'Incomplete replay verdicts')
    print('Reproduced',key,ident,'expectation',verdict['status'],'file SHA-256',digest,flush=True)


def replay(plans,where,manifest):
    files=selected(manifest)
    targets={key:{(t['path'],t['function']) for t in plan['targets']
                  if t['contract']==behavior_agent.CONTRACT} for key,plan in plans.items()}
    require({k:len(v) for k,v in files.items()}=={k:len(v) for k,v in targets.items() if v},
            'Answer fingerprints differ from the approved selection')
    if not files:
        print('No paired examples in the approved plans. No answers to replay.')
    for key,items in sorted(files.items()):
        plan=plans[key]
        project=plan['project']
        with TemporaryDirectory(prefix='answer-check-') as tmp:
            root=Path(tmp)
            for ident,hashes in items.items():
                name='answer-'+ident+'.json'
                raw=download(f'projects/{key}/{name}',hashes['json'],where)
                require(sha(raw)==hashes['json'],'Wrong answer digest')
                record=decode(raw)
                require(record['id']==ident and encode(record['origin'])==encode(where)
                        and record['project']==project and record['plan_sha256']==sha(encode(plan)),
                        'Wrong answer, publication or release')
                target=record['source']['path'],record['source']['function']
                require(target in targets[key],'Unexpected or duplicate answer target')
                targets[key].remove(target)
                (root/name).write_bytes(raw)
            clone=root/'release.git'
            clone_tag(clone,project)
            for ident,hashes in sorted(items.items()):
                check_file(root/('answer-'+ident+'.json'),clone,key,ident,hashes['json'],where)


def main():
    require(os.environ.get('GITHUB_JOB')=='replay-answers','Wrong workflow job')
    where=behavior.origin()
    require(git._git(BASE,'rev-parse','--verify','HEAD').strip().decode()==where['revision'],
            'Wrong generator checkout')
    pins=projects.registry(DATA/'projects')
    replay(behavior.plans(pins,DATA/'behavior'),where,os.environ['EXPECTED'])


if __name__=='__main__':
    main()
