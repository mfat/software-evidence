"""Run only explicitly allowlisted isolated release units. Never used by the scanner."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from .core import BASE, OID, encode, load, require, sha
from .inventory_git import repositories, source_files

REPO = 'mfat/software-evidence'
PINS = {
    'sshpilot': ('82532a45b280146a6ce8b776a6fdc1264e6a3da6', {
        'src/sshpilot/core/interaction/policy.py': '927435805b6366f7770417cdb39249fd11113eda82d40e8f36a480d3d5e44ac8'}),
    'flickterm': ('c929f518856c4e64c796c62dd1f15f86a2a18e50', {
        'src/flick-plugins-guard.c': '1d1c1435d44166b687b134dac56651b53251be730c4b349749534c13b77ce457',
        'src/flick-plugins-guard.h': 'a132600a71665385b8d4e6ac7f8d17ef48661764a6c71a682d4c83ed20b0b95f'}),
}
CASES = {
    'sshpilot': {
        'credential-display': ('Does printing a response expose the password?',
            'Check that the synthetic secret stays accessible as a field and is absent from both str and repr.',
            'Other logs, serializers and UI displays are outside this test.', [(172,179)]),
        'headless-secret-policy': ('Which prompts accept a stored password without a UI?',
            'Supply a synthetic secret. Check that password prompts accept it, interactive and unknown prompts decline it, and the interactive policy clears Remember.',
            'These are policy functions with default settings. The SSH server and real keyring are outside this test.', [(112,127),(211,225),(263,271)]),
    },
    'flickterm': {
        'plugin-clean-start': ('Does a normal plugin load leave a warning?',
            'Check the initial state and the state after starting and finishing a load.',
            'Exercises the marker file on Linux in a temporary state directory.', [(66,95)]),
        'plugin-interrupted-start': ('Does an interrupted load stay visible across restarts?',
            'Exit a helper after starting a load. Check that two later processes detect the unfinished load.',
            'The helper exits without finishing. It does not run a real plugin or test the GUI.', [(26,51),(66,85)]),
        'plugin-reset': ('Can a reset clear the interrupted-load warning?',
            'Reset the guard after an interrupted load. Check that the next process sees a clean state.',
            'The test checks the guard state. It makes no claim about which plugins the app will allow.', [(97,104)]),
    }
}
DRIVERS = {'sshpilot': ['sshpilot.py'], 'flickterm': ['flickterm.py','flickterm.c']}


def recipe(key):
    commit, paths = PINS[key]
    drivers = {'probes/'+name: sha((BASE/'probes'/name).read_bytes()) for name in DRIVERS[key]}
    drivers['portal/probe_runner.py'] = sha(Path(__file__).read_bytes())
    return dict(commit=commit, inputs=paths, drivers=drivers)


def parse_results(key, code, output):
    """Accept a complete transcript only. Suppress all child text on protocol errors."""
    names = list(CASES[key])
    error = dict.fromkeys(names,'error')
    if code not in (0,1) or len(output)>1024:
        return error
    lines = output.splitlines()
    results = {}
    for name, line in zip(names,lines):
        if line not in (name+' pass',name+' fail'):
            return error
        results[name] = line.split(' ')[1]
    if len(lines)!=len(names) or code!=int('fail' in results.values()):
        return error
    return results


def _run(key, sources):
    inputs = PINS[key][1]
    require(set(sources)==set(inputs) and all(sha(sources[p])==h for p,h in inputs.items()),
            'Probe inputs do not match the allowlisted SHA-256 digests')
    with TemporaryDirectory(prefix='evidence-case-') as name:
        root=Path(name)
        for path,raw in sources.items():
            (root/Path(path).name).write_bytes(raw)
        env=dict(PATH='/usr/bin:/bin', LC_ALL='C.UTF-8', HOME=name, TMPDIR=name,
                 XDG_STATE_HOME=str(root/'state'), XDG_CONFIG_HOME=str(root/'config'),
                 XDG_CACHE_HOME=str(root/'cache'), XDG_DATA_HOME=str(root/'data'))
        try:
            proc=subprocess.run([sys.executable,'-I','-S','-B',str(BASE/'probes'/DRIVERS[key][0])],
                env=env,cwd=root,timeout=40,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,check=False)
            return parse_results(key,proc.returncode,proc.stdout.decode('ascii'))
        except (OSError,UnicodeError,subprocess.TimeoutExpired):
            return dict.fromkeys(CASES[key],'error')


def run_from_git(key, repo):
    commit, inputs=PINS[key]
    sources={path:raw for path,_,raw,skip in source_files(repo,commit,key) if path in inputs and not skip}
    return dict(**recipe(key), results=_run(key,sources))


def actions_identity():
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')==REPO
            and os.environ.get('GITHUB_REF')=='refs/heads/main','Expected the evidence workflow on main')
    return dict(repo=REPO, run=int(os.environ['GITHUB_RUN_ID']), attempt=int(os.environ['GITHUB_RUN_ATTEMPT']),
                revision=os.environ['GITHUB_SHA'],job='probes')


def validate(report,projects,*,live=False):
    require(set(report)=={'schema','origin','checked','platform','python','projects'} and
            report['schema']=='software-evidence/probes/1','Unexpected test result shape')
    origin=report['origin']
    require(origin['repo']==REPO and origin['job']=='probes' and re.fullmatch(OID,origin['revision'])
            and set(origin)=={'repo','run','attempt','revision','job'}
            and all(type(origin[k]) is int and 0<origin[k]<10**18 for k in ('run','attempt')),
            'Invalid probe workflow identity')
    if live:
        require(origin==actions_identity(), 'Test results are from another run or attempt')
    require(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00',report['checked']) and
            datetime.fromisoformat(report['checked']) and report['platform']=='ubuntu-24.04'
            and re.fullmatch(r'3\.\d+\.\d+',report['python']), 'Unknown test environment')
    require(set(report['projects'])==set(projects)==set(PINS),'Missing project results')
    for key,item in report['projects'].items():
        require(set(item)=={'commit','drivers','inputs','results'} and
                all(item[k]==v for k,v in recipe(key).items()) and item['commit']==projects[key]['commit'],
                'Stale test inputs or test harness')
        require(item['results'].keys()==CASES[key].keys() and all(
            outcome in ('pass','fail','error') for outcome in item['results'].values()),'Invalid case results')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',choices=tuple(PINS))
    parser.add_argument('--git',type=Path)
    parser.add_argument('--actions',action='store_true')
    args=parser.parse_args()
    if not args.actions:
        if not (args.project and args.git):
            parser.error('Specify --project and --git to run an isolated release check')
        result=run_from_git(args.project,args.git)
        print(json.dumps(result,indent=2))
        return int(set(result['results'].values())!={'pass'})
    require(not (args.git or args.project) and os.environ.get('GITHUB_JOB')=='probes','Wrong workflow job')
    origin=actions_identity()
    values,_=load()
    pins={k:dict(main_sha=v[0]) for k,v in PINS.items()}
    require(all(v['commit']==PINS[k][0] for k,v in values['projects'].items()),'Update test pins before publication')
    with repositories(values,pins,fetch=True) as roots:
        projects={k:run_from_git(k,root) for k,root in roots.items()}
    report=dict(schema='software-evidence/probes/1',origin=origin,projects=projects,
                checked=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                platform='ubuntu-24.04',python=platform.python_version())
    validate(report,values['projects'],live=True)
    for key,project in projects.items():
        for case,status in project['results'].items():
            print(f"{key} {project['commit']} {case} {status}")
    # Results are data. Even a failed check must be visible to readers.
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as handle:
        handle.write('report='+encode(report).decode())
    return 0


if __name__=='__main__':
    sys.exit(main())
