"""Check retained 5B inventories against recorded receipts, without contacting Pages."""
import json
from pathlib import Path

from portal.core import require, sha
from tools.check_combined import inventory


ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = '29534e24cb97bf4729f04ea1b369956edd3ead50'
EVENTS = ('push', 'workflow_dispatch', 'schedule')


def replay(record, root=ROOT):
    require(record['candidate'] == CANDIDATE, 'Unexpected candidate')
    folder = root / 'evidence/5b'
    frozen = (folder / 'frozen.sha256').read_bytes()
    lock = (root / 'requirements-rehearsal.txt').read_bytes()
    publications = record['publications']
    require('push' in publications and set(publications) <= set(EVENTS), 'Unexpected events')
    missing = [event for event in EVENTS if event not in publications]
    require(record['pending'] == missing, 'Incorrect pending events')
    require(record['status'] == ('open' if missing else 'passed'), 'Incorrect decision')
    baseline = publications['push']['rebuild']
    require(baseline['manifest_sha256'] == sha(frozen) and
            baseline['files'] == len(frozen.splitlines()) == 80 and
            baseline['lock_sha256'] == sha(lock), 'Frozen inputs differ')
    expected = {job['name'] for job in publications['push']['jobs']}
    require(len(expected) == 15, 'Incomplete job list')
    seen_runs, seen_jobs, counts = set(), set(), {}
    for event, run in publications.items():
        require(run['run'] not in seen_runs, 'Repeated run')
        seen_runs.add(run['run'])
        jobs = run['jobs']
        require(len(jobs) == len(expected) and {j['name'] for j in jobs} == expected and
                all(j['conclusion'] == 'success' for j in jobs), 'Incomplete publication')
        for job in jobs:
            require(job['id'] not in seen_jobs, 'Repeated job')
            seen_jobs.add(job['id'])
        rebuilds = {j['id'] for j in jobs if j['name'] in
                    ('build', 'Rebuild frozen evidence in a clean container')}
        require(len(rebuilds) == 2 and sorted(rebuilds) == sorted(run['matching_rebuild_jobs'])
                and run['rebuild'] == baseline, 'Rebuild receipts differ')
        raw = (folder / (event + '.sha256')).read_bytes()
        count = len(inventory(raw, run['predeploy_sha256'])) + 1
        require(run['verified'] == dict(manifest_sha256=sha(raw), public_files=count),
                'Live receipt differs')
        counts[event] = count
    return dict(public_files=counts, pending=missing, status=record['status'])


if __name__ == '__main__':
    saved = json.loads((ROOT / 'evidence/milestone-5b.json').read_bytes())
    result = replay(saved)
    print(json.dumps(result, sort_keys=True))
    if result['pending']:
        raise SystemExit(1)
