"""Run the verifier against one fixed synthetic Git project. No real repository is modified."""
import argparse
from copy import deepcopy
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from portal import behavior, behavior_agent, project_identity as identity, project_site, projects, trials
from portal.core import BASE, decode, encode, read, require, sha

# Never accept source, input or executable instructions from a report or caller.
SOURCE=b'''raise RuntimeError("the application must never start")

def enabled(value):
    return value == "on"

def always_on(value):
    return True

def broken(value):
    if value == "off":
        return value.hostname
    return value == "on"
'''
PAIR=dict(input='on',expect='true',control='off',control_expect='false')
# Fixed synthetic observation clock for byte-identical inputs across workers.
# The outer report separately records the actual time the trials finished.
TIME='2000-01-01T00:00:00+00:00'
EDITED_TIME='2000-01-02T00:00:00+00:00'


def _git(cwd,*args):
    env={k:os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR') if k in os.environ}
    env.update(LC_ALL='C',GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',
               GIT_AUTHOR_DATE=TIME,GIT_COMMITTER_DATE=TIME,GIT_ALLOW_PROTOCOL='file')
    subprocess.run(['git','-c','user.name=Trial','-c','user.email=trial@example.invalid',
                    '-c','core.hooksPath='+os.devnull,*args],env=env,cwd=cwd,check=True,timeout=30,
                   stdout=subprocess.DEVNULL,stdin=subprocess.DEVNULL)


def _fixture(root):
    repo=root/'original'
    repo.mkdir()
    _git(repo,'init','-q','--template=','--object-format=sha1','-b','main')
    path=repo/'switch.py'
    path.write_bytes(SOURCE)
    _git(repo,'add','switch.py')
    _git(repo,'commit','-qm','Synthetic release')
    _git(repo,'tag','v1')
    path.write_bytes(b'raise RuntimeError("wrong revision")\n')
    _git(repo,'commit','-qam','Development')
    pin=projects.register('example/fixture',tag='v1',local=repo)
    require(pin['commit']==trials.FIXTURE,'Unexpected synthetic source revision')
    snapshot=projects.observe(pin,repo)
    require(snapshot['commit']!=pin['commit'],'Fixture needs a different default branch')
    snapshot['checked_at']=TIME
    source=projects.collect(pin,snapshot,repo)
    entries=list(behavior.release_files(pin,repo))
    drafts=[]
    for name in ('enabled','always_on','broken'):
        target=behavior.chosen(pin,entries,'switch.py:'+name)
        packet=behavior_agent.request(pin,target)
        reply=dict(request_sha256=sha(encode(packet)),pairs=[PAIR])
        drafts.append(behavior_agent.draft(pin,target,packet,reply))
    plan=behavior.discover(pin,entries,drafts=drafts,examples_only=True)
    for folder,value in [('registry',pin),('plans',plan)]:
        (root/folder).mkdir()
        (root/folder/'fixture.json').write_bytes(encode(value))
    execution=behavior.execute(plan,pin,repo)
    measured=behavior.report(plan,execution,observed_at=TIME)
    require([g['function'] for g in measured['results']]==['always_on','broken','enabled']
            and execution['states']==['PF','PE','PP'],'Unexpected synthetic measurements')
    for name in ('clone','moved'):
        _git(root,'clone','-q','--bare','--no-local','--template=',str(repo),str(root/name))
        require(projects.local_tag(root/name,'v1')==pin['commit'],'Wrong release clone')
    _git(root/'moved','update-ref','refs/tags/v1',snapshot['commit'],pin['commit'])
    require(projects.local_tag(root/'moved','v1')==snapshot['commit'],'Tag did not move')
    repo.rename(root/'retired')
    return source,measured


def _site(root,name,source,measured):
    directory=root/name
    manifest=project_site.save(directory,{'fixture':source},{'fixture':measured})
    project_site.read_site(directory,{'fixture':source['project']})
    answers={}
    for path in (directory/'fixture').glob('answer-*.json'):
        answer=read(path)
        answers[answer['source']['function']]=answer
    require(set(answers)=={'enabled','always_on','broken'},'Missing synthetic answer')
    return manifest,answers


def invoke(args):
    run=subprocess.run([sys.executable,'-B','-m','portal',*map(str,args)],cwd=BASE,
                       stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,timeout=420)
    return run.returncode,decode(run.stdout)


def _attempt(root,scenario,record,ident,expected=None):
    path=root/(scenario+'.json')
    path.write_bytes(encode(record))
    html=root/(scenario+'.html')
    clone=root/('moved' if scenario=='moved_tag' else 'clone')
    args=['projects','verify-answer','--project','fixture','--registry',root/'registry',
          '--plans',root/'plans','--id',ident,'--git',clone,'--report',path,'--html',html]
    if expected is not None:
        args.extend(['--expected',expected])
    code,result=invoke(args)
    require('receipt_error' not in result and result['sha256']==sha(path.read_bytes())
            and ('error' in result)==(code==1),'Invalid CLI result for '+scenario)
    text=html.read_text(encoding='utf-8')
    require(result['sha256'] in text and f'Exit code {code}' in text,'Receipt mismatch')
    if scenario in ('failed','error','missing'):
        label={'failed':'Expectation failed','error':'Run error','missing':'Missing case'}[scenario]
        require(label in text and ('Replay matched' in text)==(scenario!='missing'),'Wrong receipt verdict')
    return dict(scenario=scenario,exit_code=code,reason=result['reason'],sha256=result['sha256'],
                verification=result['verification'])


def exercise(where=None):
    with TemporaryDirectory(prefix='verification-trials-') as tmp:
        root=Path(tmp)
        source,measured=_fixture(root)
        manifest,records=_site(root,'site',source,measured)
        original=records['enabled']
        ident=original['id']
        # Keep the digest outside the site before changing anything.
        retained=sha(encode(original))
        rows=[_attempt(root,'good',original,ident,retained)]
        edits=[('file',('source','sha256'),sha(SOURCE+b'# different file\n')),
               ('tag',('project','tag'),'v2'),('control',('cases',1,'expected'),'true'),
               ('project',('project','id'),'other'),('platform',('environment','platform'),'linux/arm64'),
               ('generator',('generator','sha256'),'0'*64)]
        for scenario,keys,value in edits:
            changed=deepcopy(original)
            field=changed
            for k in keys[:-1]:
                field=field[k]
            require(field[keys[-1]]!=value,'Trial did not change its input')
            field[keys[-1]]=value
            rows.append(_attempt(root,scenario,changed,ident))
        rows.append(_attempt(root,'moved_tag',original,ident,retained))
        updated,edited=_site(root,'edited',source,dict(measured,observed_at=EDITED_TIME))
        redated=edited['enabled']
        require(manifest!=updated and redated==dict(original,observed_at=EDITED_TIME)
                and (root/'site/catalog.json').read_bytes()!=(root/'edited/catalog.json').read_bytes(),
                'Edited record did not rebuild its containing site')
        rows.append(_attempt(root,'redated',redated,ident))
        rows.append(_attempt(root,'retained',redated,ident,retained))
        failed,error=records['always_on'],records['broken']
        rows.append(_attempt(root,'failed',failed,failed['id'],sha(encode(failed))))
        missing=deepcopy(original)
        missing['cases'].pop()
        rows.append(_attempt(root,'missing',missing,ident))
        rows.append(_attempt(root,'error',error,error['id'],sha(encode(error))))
    return trials.validate(dict(schema=trials.SCHEMA,origin=where,observed_at=identity.now(),
        generator_sha256=identity.generator_digest(),fixture_commit=source['project']['commit'],
        platform=behavior.sandbox.PLATFORM,image=behavior.sandbox.IMAGE,trials=rows))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out',type=Path,help='Write the report to a new directory')
    mode.add_argument('--actions',action='store_true',help='Send measurements from the read-only test jobs')
    args=parser.parse_args()
    if args.actions:
        job=os.environ['GITHUB_JOB']
        require(job in ('behavior','behavior-replay'),'Wrong trial job')
        where=identity.origin()
        identity.check_revision(where)
    else:
        where=None
        require(not args.out.exists() and not args.out.is_symlink(),'Choose a new output directory')
    for program in ('git','docker'):
        if shutil.which(program) is None:
            parser.error(f'Install {program} before running the verification trials.')
    report=exercise(where)
    raw=encode(report)
    digest=trials.comparison(report)
    if args.actions:
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
            if job=='behavior':
                output.write('report='+raw.decode())
            else:
                print('digest='+digest,file=output)
    else:
        args.out.mkdir(parents=True)
        (args.out/'report.json').write_bytes(raw)
        (args.out/'index.html').write_bytes(trials.trial_page.render(report))
    print('Verifier trial comparison SHA-256',digest,file=sys.stderr)
    sys.stdout.buffer.write(raw)


if __name__=='__main__':
    try:
        main()
    except (OSError,subprocess.SubprocessError) as exc:
        sys.exit(f'Verification trials stopped ({type(exc).__name__}). Check Git, Docker and the output path.')
    except ValueError as exc:
        sys.exit('Verification trials stopped. '+str(exc))
