"""Run and verify fixed release checks against pinned Git objects."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import generated, probe_runner
from .core import BASE, DATA, DIGEST, PROJECT, encode, load, read, require, sha
from .curated_git import repositories, source_files

# These are fixed local programs. No command, driver path or revision comes from a queue.
SUITES = {
    'ssh_credentials': ('sshpilot', 5, ('ssh_credentials.py',)),
    'ssh_connections': ('sshpilot', 5, ('ssh_connections.py',)),
    'ssh_storage': ('sshpilot', 9, ('ssh_storage.py',)),
    'ssh_requests': ('sshpilot', 9, ('ssh_requests.py',)),
    'flickterm_pilot': ('flickterm', 10, ('flickterm_pilot.py', 'flickterm_pilot.c')),
    'flick_lifecycle': ('flickterm', 10, ('flick_lifecycle.py', 'flick_lifecycle.c')),
    'flick_preferences': ('flickterm', 4, ('flick_preferences.py', 'flick_preferences.c')),
    'flick_desktop': ('flickterm', 4, ('flick_desktop.py', 'flick_desktop.c')),
}
FIELDS = ('question', 'finding', 'method', 'limit', 'open')
SCHEMA = 'software-evidence/investigation-results/1'


def check_suite(name, spec):
    key, count, _ = SUITES[name]
    require(set(spec) == {'project','commit','inputs','cases'} and spec['project'] == key
            and spec['commit'] == probe_runner.PINS[key][0], 'Unexpected release or suite')
    inputs = spec['inputs']
    suffix = '.py' if key == 'sshpilot' else '.c'
    require(inputs and all(re.fullmatch(r'src/(?:[\w-]+/)*[\w-]+[.](?:py|c)', path, re.ASCII)
            and path.endswith(suffix) and re.fullmatch(DIGEST, digest)
            for path, digest in inputs.items()), 'Unexpected investigation inputs')
    require(len(spec['cases']) == count, 'Wrong investigation count')
    for case in spec['cases']:
        require(set(case) == {*FIELDS, 'record','id','references'} and
                re.fullmatch(PROJECT, case['id']) and re.fullmatch(DIGEST, case['record']) and
                all(isinstance(case[k],str) and case[k].strip() for k in FIELDS)
                and len(case['references']) >= 2, 'Incomplete investigation')
        for ref in case['references']:
            a,b = ref['lines']
            require(set(ref) == {'path','lines','why'} and ref['path'] in inputs
                    and type(a) is type(b) is int and 1 <= a <= b
                    and isinstance(ref['why'],str) and ref['why'].strip(), 'Bad source reference')


def plan():
    suites = {}
    ids, records = set(), set()
    for name, (_,_,drivers) in SUITES.items():
        spec = read(DATA/'investigations'/(name+'.json'))
        check_suite(name, spec)
        for c in spec['cases']:
            require(c['id'] not in ids and c['record'] not in records, 'Repeated case or call')
            ids.add(c['id'])
            records.add(c['record'])
        suites[name] = dict(spec, drivers={'probes/'+f: sha((BASE/'probes'/f).read_bytes()) for f in drivers})
    return dict(suites=suites, runner_sha256=sha(Path(__file__).read_bytes()))


def covers(case, record):
    return (case['record'] == record['id'] and record['rule'] is None and
            any(ref['path'] == record['path'] and ref['lines'][0] <= record['line']
                and ref['lines'][1] >= record['end'] for ref in case['references']))


def reconstruct(key, commit, files):
    """Reconstruct each original source ID, including its Git blob and line digest."""
    from . import curated_c as c_inventory, curated_py as py_inventory
    scanner = py_inventory if key == 'sshpilot' else c_inventory
    found, lengths = {}, {}
    for path,(blob,raw) in files.items():
        lengths[path] = len(raw.splitlines())
        calls = scanner.scan(path, raw.decode('utf-8-sig'))
        generated.annotate(key, raw, calls)
        for c in calls:
            if 'span' in c:
                item = generated.record(key,commit,dict(path=path,blob=blob),c)
                found[item['id']] = item
    return found, lengths


def confirm(spec, files):
    require(files.keys() == spec['inputs'].keys() and
            all(sha(files[p][1]) == h for p,h in spec['inputs'].items()),
            'Wrong or missing source bytes for investigation')
    found, lengths = reconstruct(spec['project'],spec['commit'],files)
    for case in spec['cases']:
        require(case['record'] in found and covers(case,found[case['record']])
                and all(ref['lines'][1] <= lengths[ref['path']] for ref in case['references']),
                'The cited call or line range was not reproduced')


def parse(names, code, output):
    bad = dict.fromkeys(names, 'error')
    if code not in (0,1) or len(output) > 2048:
        return bad
    lines = output.splitlines()
    if len(lines) != len(names):
        return bad
    results = {}
    for name,line in zip(names,lines):
        if line not in (name+' pass',name+' fail'):
            return bad
        results[name] = line.split()[1]
    return results if code == int('fail' in results.values()) else bad


def exercise(name, spec, files):
    confirm(spec,files)
    names = [c['id'] for c in spec['cases']]
    drivers = SUITES[name][2]
    require(spec['drivers'] == {'probes/'+d:sha((BASE/'probes'/d).read_bytes()) for d in drivers},
            'Investigation drivers changed')
    with TemporaryDirectory(prefix='release-test-') as home:
        root = Path(home)
        for path,(_,raw) in files.items():
            dest = root/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(raw)
        env = dict(PATH='/usr/bin:/bin', LC_ALL='C.UTF-8', HOME=home, TMPDIR=home,
                   XDG_STATE_HOME=str(root/'state'), XDG_CONFIG_HOME=str(root/'config'),
                   XDG_CACHE_HOME=str(root/'cache'), XDG_DATA_HOME=str(root/'data'))
        try:
            proc = subprocess.run([sys.executable,'-I','-S','-B',str(BASE/'probes'/drivers[0])],
                                  cwd=root,env=env,timeout=60,stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=False)
            return parse(names,proc.returncode,proc.stdout.decode('ascii'))
        except (OSError,UnicodeError,subprocess.TimeoutExpired):
            return dict.fromkeys(names,'error')


def run_from_git(key, repo, recipe):
    suites = {n:s for n,s in recipe['suites'].items() if s['project'] == key}
    paths = {p for s in suites.values() for p in s['inputs']}
    commit = probe_runner.PINS[key][0]
    sources = {p:(oid,raw) for p,oid,raw,skip in source_files(repo,commit,key) if p in paths and not skip}
    results = {}
    for name,spec in suites.items():
        results.update(exercise(name,spec,{p:sources[p] for p in spec['inputs'] if p in sources}))
        for case in spec['cases']:
            print(key,commit,case['id'],case['record'],results[case['id']])
    return results


def validate(receipt, origin):
    recipe = plan()
    require(set(receipt) == {'schema','origin','checked','python','platform','plan_sha256','results'}
            and receipt['schema'] == SCHEMA and receipt['origin'] == origin
            and receipt['plan_sha256'] == sha(encode(recipe)), 'Wrong investigation run, inputs or drivers')
    require(re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00',receipt['checked'])
            and datetime.fromisoformat(receipt['checked']) and receipt['platform'] == 'ubuntu-24.04'
            and re.fullmatch(r'3\.\d+\.\d+',receipt['python']), 'Unexpected investigation environment')
    names = {c['id'] for s in recipe['suites'].values() for c in s['cases']}
    require(receipt['results'].keys() == names and all(
        x in ('pass','fail','error') for x in receipt['results'].values()), 'Invalid investigation results')
    return recipe


def check_daily(key, repo):
    """Smoke-test every fixed daily driver, independently of the rotating model jobs.

    The generated report binds the outcomes of both read-only jobs. They inform
    portable requests. Only the separate receipt workflow can publish a daily
    finding. Check the interpretation before treating a driver as available.
    """
    from . import agent_behavior, agent_protocol
    commit = probe_runner.PINS[key][0]
    adapters = {i:a for i,a in agent_behavior.ADAPTERS.items() if a['record']['project']==key}
    paths = {a['record']['path'] for a in adapters.values()}
    sources = {p:(oid,raw) for p,oid,raw,skip in source_files(repo,commit,key) if p in paths and not skip}
    records, _ = reconstruct(key,commit,sources)
    results = {}
    for ident,adapter in adapters.items():
        record = records.get(ident)
        require(record and record['rule'] is None, 'Daily record did not reproduce')
        context = dict(record=record,filesha256=sha(sources[record['path']][1]))
        result = agent_behavior.run(context,repo)
        if result['outcome']=='pass':
            facts = agent_protocol.observations(dict(record=record,reviewed_behavior=result,draft={'open':''}))
            require(facts['observed'], 'No matching interpretation for this daily driver')
        results[ident] = result['outcome']
        print('Daily driver',key,commit,adapter['driver'],ident,result['outcome'])
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',choices=tuple(probe_runner.PINS))
    parser.add_argument('--git',type=Path)
    parser.add_argument('--actions',action='store_true')
    parser.add_argument('--with-daily',action='store_true',help='Also exercise all fixed daily drivers')
    args = parser.parse_args()
    recipe = plan()
    if not args.actions:
        if not (args.project and args.git):
            parser.error('Supply --project and --git to reproduce one release')
        results = run_from_git(args.project,args.git,recipe)
        if args.with_daily:
            results.update(check_daily(args.project,args.git))
        return int(set(results.values()) != {'pass'})
    require(not (args.project or args.git) and os.environ.get('GITHUB_JOB') == 'probes','Wrong workflow job')
    origin = probe_runner.actions_identity()
    data,_ = load()
    pins = {k:dict(main_sha=v[0]) for k,v in probe_runner.PINS.items()}
    require(all(meta['commit'] == pins[key]['main_sha'] for key,meta in data['projects'].items()),
            'Review the release pins before running')
    results = {}
    with repositories(data,pins,fetch=True) as roots:
        for key,root in roots.items():
            results.update(run_from_git(key,root,recipe))
            if args.with_daily and set(check_daily(key,root).values()) != {'pass'}:
                print('::warning::A fixed daily driver did not pass for '+key)
    receipt = dict(schema=SCHEMA, origin=origin, checked=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                   platform='ubuntu-24.04',python=platform.python_version(),plan_sha256=sha(encode(recipe)),
                   results=results)
    validate(receipt,origin)
    # Publish measured failures and errors too. Never relay arbitrary child output.
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as handle:
        handle.write('report='+encode(receipt).decode())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
