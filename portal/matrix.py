"""Generate bounded test combinations and exercise them on pinned release functions."""
import argparse
import os
from pathlib import Path
import subprocess

from . import agent_behavior, case_plans, investigations, probe_runner
from .core import BASE, encode, load, require, sha
from .inventory_git import repositories, source_files

SCHEMA = 'software-evidence/generated-tests/2'
PATH = 'investigations/generated.json'
PAGE = 'investigations/generated.html'


def cases(key, repo, *, reverse=False, integration_only=False):
    """Never execute a path or input supplied by an agent or a saved report."""
    plans = {n:s for n,s in case_plans.PLANS.items()
             if s['project']==key and (not integration_only or 'integration' in s)}
    require(plans,'No matching test suites')
    paths = {s['path'] for s in plans.values()}
    commit = probe_runner.PINS[key][0]
    files = {p:(oid,raw) for p,oid,raw,skip in source_files(repo,commit,key) if p in paths and not skip}
    require(files.keys()==paths, 'Missing generated test source')
    records, lengths = investigations.reconstruct(key,commit,files)
    results = {}
    for name,s in plans.items():
        blob,raw = files[s['path']]
        record = records.get(s['record'])
        start,end = s['lines']
        require(record and record['rule'] is None and all(record[k]==s[k]
                for k in ('commit','project','path','blob','line'))
                and 1<=start<=s['line']<=record['end']<=end<=lengths[s['path']]
                and sha(raw)==s['filesha256'] and s['commit']==commit and blob==s['blob'],
                'Generated case does not match pinned source')
        driver = (BASE/s['driver']).read_bytes()
        require(sha(driver)==s['driver_sha256'], 'Generated test driver changed')
        combinations = case_plans.inputs(s)
        outcomes = {}
        for indices in reversed(combinations) if reverse else combinations:
            try:
                value = agent_behavior._exercise(s,raw,driver,indices)
            except (OSError, subprocess.SubprocessError):
                value = 'error'
            outcomes[indices] = value
            print('Generated',key,commit,name,'.'.join(map(str,indices)),value,flush=True)
        results[name] = [outcomes[i] for i in combinations]
    return results


def receipt(origin, results, daily):
    require(daily.keys()==agent_behavior.ADAPTERS.keys()
            and all(v in ('pass','fail','error') for v in daily.values()),'Incomplete daily results')
    bound = {ident:dict(outcome=daily[ident],driver_sha256=sha((BASE/a['driver']).read_bytes()))
             for ident,a in agent_behavior.ADAPTERS.items()}
    return dict(schema=SCHEMA,origin=origin,plan_sha256=case_plans.PLAN_SHA256,
                programs={p:sha((BASE/p).read_bytes()) for p in
                          ('portal/matrix.py','portal/case_plans.py','portal/agent_behavior.py',
                           'portal/investigations.py','portal/agent_claims.py')},
                daily=bound,results=results)


def agree(first, second):
    # The second job regenerates every test from Git in reverse order.
    require(sha(encode(first))==second,'Independent generated test results disagree')
    return first


def publish(files, execution, origin):
    from . import matrix_page
    from .core import decode
    daily = {ident:v['outcome'] for ident,v in execution['daily'].items()}
    require(execution == receipt(origin, execution['results'],daily)
            and execution['results'].keys()==case_plans.PLANS.keys(), 'Unexpected generated test report')
    apps = decode(files['architecture/evidence.json'])['projects']
    suites = {}
    for name,s in case_plans.PLANS.items():
        app = apps[s['project']]
        rows = {r['id']:r for r in app['release']['records']}
        require(s['tag']==app['tag'] and s['record'] in rows and
                all(rows[s['record']][k]==s[k] for k in ('commit','project','path','blob','line'))
                and sha((BASE/s['driver']).read_bytes())==s['driver_sha256'], 'Unbound generated test')
        choices = case_plans.inputs(s)
        values = execution['results'][name]
        require(type(values) is list and len(values)==len(choices)
                and all(x in ('pass','fail','error') for x in values), 'Incomplete generated cases')
        suites[name] = dict(s,cases=[dict(inputs=list(i),outcome=value)
                                     for i,value in zip(choices,values,strict=True)])
        if set(values)!={'pass'}:
            suites[name]['facts'] = []
    # A failed combination and a passing no-argument suite must not jointly
    # advertise observations for the same location through different channels.
    for spec in suites.values():
        if 'integration' in spec:
            group = {case['outcome'] for case in spec['cases']}
            require((group=={'pass'})==(daily[spec['record']]=='pass'),
                    'Integration suite disagrees with the individual runs')
    report = dict(schema=SCHEMA,origin=origin,execution=execution,
                  jobs=['probes','regenerate'],suites=suites)
    files[PATH] = encode(report)
    files[PAGE] = matrix_page.render(report)
    return dict(path=PATH,page=PAGE,sha256=sha(files[PATH]),page_sha256=sha(files[PAGE]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actions',action='store_true')
    parser.add_argument('--project',choices=tuple(probe_runner.PINS))
    parser.add_argument('--git',type=Path)
    parser.add_argument('--integration-only',action='store_true',
                        help='Only run local integration tests in a release clone')
    args = parser.parse_args()
    if not args.actions:
        if not (args.git and args.project):
            parser.error('Supply --git and --project to run locally')
        results = cases(args.project,args.git,integration_only=args.integration_only)
        return int(any(status!='pass' for group in results.values() for status in group))
    job = os.environ.get('GITHUB_JOB')
    require(job in ('probes','regenerate') and not (args.git or args.project or args.integration_only), 'Wrong job')
    origin = probe_runner.actions_identity()
    data,_ = load()
    pins = {key:dict(main_sha=spec[0]) for key,spec in probe_runner.PINS.items()}
    require(all(pins[k]['main_sha']==p['commit'] for k,p in data['projects'].items()),'Pin changed')
    results, daily = {}, {}
    with repositories(data,pins,fetch=True) as roots:
        for key,root in roots.items():
            daily.update(investigations.check_daily(key,root))
            results.update(cases(key,root,reverse=job=='regenerate'))
    if set(daily.values())!={'pass'}:
        print('::warning::One or more fixed daily checks failed. See the generated results.')
    raw = encode(receipt(origin,results,daily))
    digest = sha(raw)
    print('Generated tests SHA-256',digest)
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as out:
        if job=='probes':
            out.write('matrix='+raw.decode())
        else:
            print('digest='+digest,file=out)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
