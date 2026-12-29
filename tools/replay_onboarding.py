"""Reproduce the two staged publications in a fresh, read-only checkout."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from portal import behavior, behavior_agent, deployed, inventory_git as git, onboarding
from portal import project_answer, project_identity as identity, project_site
from portal.core import BASE, decode, encode, read, require, sha
from tools.replay_answers import clone_tag


def verify(pin, clone, where, path, digest, operation, ident=None):
    # Only local configuration supplies selectors, commands, registrations and test plans.
    source = operation == 'report'
    command = [sys.executable, '-B', '-S', '-m', 'portal',
               'behavior' if operation == 'behavior' else 'projects',
               'verify-answer' if operation == 'answer' else 'verify',
               '--registry', str(onboarding.ROOT / 'projects'), '--project', pin['id'],
               '--report', str(path), '--git', str(clone), '--expected', digest,
               '--publication', f"{where['repo']}@{where['run']}.{where['attempt']}"]
    if not source:
        command.extend(['--plans', str(onboarding.ROOT / 'behavior')])
    if ident:
        command.extend(['--id', ident])
    result = subprocess.run(command, cwd=BASE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            check=True, timeout=420)
    verdict = decode(result.stdout)
    checks = dict(internal_consistency='match', independent_digest='match', source_replay='match',
                  behavioral_replay='not_applicable' if source else 'match',
                  expectation='not_applicable' if source else 'supported')
    require(verdict['project'] == pin['id'] and verdict['pin'] == pin and verdict['sha256'] == digest
            and verdict['publication_check'] == 'match' and encode(verdict['origin']) == encode(where)
            and verdict['verification'] == checks, 'Incomplete or mismatched replay verdict')
    if source:
        require(verdict['registry'] == verdict['git'] == 'match' and verdict['runtime'] == 'not_run',
                'Wrong source replay scope')
    return verdict


def check_project(site, clone, where, receipt, pin, report, selected, plan, measured):
    key = pin['id']
    commit = git._oid(report['snapshot']['commit'])
    call = next((c for c in report['release']['calls'] if c['id'] == selected), None)
    require(call and call['observation'], 'No selected observation in this release')
    clone_tag(clone, pin)
    if commit != pin['commit']:
        git._git(clone, 'fetch', '--depth=1', '--no-tags', '--no-recurse-submodules',
                 '--no-write-fetch-head', '--no-auto-maintenance',
                 'https://github.com/' + pin['repo'] + '.git', commit, fetch=True)

    def run(operation, filename, ident=None):
        path = key + '/' + filename
        return verify(pin, clone, where, site / path, receipt['files'][path], operation, ident)

    full = run('report', 'report.json')
    require(all(full[part] == report[part]['counts'] for part in ('release', 'branch')),
            'Source inventory counts changed')
    one = run('report', 'report.json', selected)
    require(one['revision'] == 'release' and one['commit'] == pin['commit']
            and encode(one['call']) == encode(call), 'Wrong single observation')
    row = dict(project=key, release=pin['commit'], branch=commit, origin=where,
               manifest_sha256=receipt['manifest_sha256'], report_sha256=full['sha256'],
               report_checks=full['verification'], call_id=selected, rule=call['observation']['id'],
               observation_checks=one['verification'], call_sha256=sha(encode(call)), source_runtime=full['runtime'])
    if plan is not None:
        behavior.unpack(measured, report, plan)
        require(len(plan['targets']) == 1 and plan['targets'][0]['contract'] == behavior_agent.CONTRACT
                and measured['counts'] == {'functions': 1, 'cases': 2, 'controls': 1, 'error': 0, 'fail': 0, 'pass': 2},
                'Expected a successful example and contrasting control')
        target = plan['targets'][0]
        answer_id = project_answer._identity(pin, target)[0]
        check = run('behavior', 'behavior.json')
        answer = run('answer', f'answer-{answer_id}.json', answer_id)
        require(check['counts'] == measured['counts'] and answer['id'] == answer_id
                and answer['commit'] == pin['commit'] and answer['status'] == 'supported'
                and answer['replayed_cases'] == 2
                and encode(answer['cases']) == encode(measured['results'][0]['cases']),
                'Incomplete replay of the approved pair')
        row.update(behavior_sha256=check['sha256'], behavior_checks=check['verification'],
                   answer_id=answer_id, answer_sha256=answer['sha256'], answer_checks=answer['verification'],
                   counts=check['counts'], plan_sha256=sha(encode(plan)))
    return dict(row, checked_at=identity.now())


def replay(base, expected, where):
    pins, plans, selected = onboarding.inputs()
    with TemporaryDirectory(prefix='onboarding-') as directory:
        site = Path(directory) / 'site'
        receipt = deployed.verify(base.rstrip('/') + '/' + onboarding.PREFIX, expected, attempts=6,
                                  refresh=f"{where['run']}-{where['attempt']}", keep=site)
        catalog = read(site / 'catalog.json')
        require(receipt['manifest_sha256'] == expected and catalog.get('collection') == onboarding.NAME
                and catalog.get('observations') == selected,
                'Wrong staged publication')
        reports, results = project_site.read_site(site, pins, with_tests=True)
        require(plans.keys() == results.keys() and len(plans) == 1
                and all(encode(r['origin']) == encode(where) for r in [*reports.values(), *results.values()]),
                'Unexpected plans or workflow origin')
        return [check_project(site, site.parent / (key + '.git'), where, receipt, pin,
                              reports[key], selected[key], plans.get(key), results.get(key))
                for key, pin in pins.items()]


def main():
    require(os.environ.get('GITHUB_JOB') == 'replay-onboarding', 'Wrong workflow job')
    where = identity.origin()
    identity.check_revision(where)
    for row in replay(os.environ['BASE'], os.environ['EXPECTED'], where):
        print('REPLAY', encode(row).decode().rstrip(), flush=True)


if __name__ == '__main__':
    main()
