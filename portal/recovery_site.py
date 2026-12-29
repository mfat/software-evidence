"""Bind a controlled recovery drill to both complete standalone publications."""
from . import project_site, recovery_page
from .core import encode, require, sha

SCHEMA = 'software-evidence/recovery/1'
ALTERED = b'<!doctype html><title>Controlled recovery trial</title>Changed test copy.\n'
CASES = {
    'provider_unavailable': 'The provider stopped answering during the branch lookup.',
    'tag_moved': 'The release tag moved to another commit with identical files.',
    'worker_disagreement': 'The two worker receipts disagreed on the control result.',
}


def publish(files, data, repositories, tests):
    source, report = data
    require(repositories and tests and source and
            {k:r['project'] for k,r in source.items()} == {k:r['project'] for k,r in repositories.items()},
            'Recovery needs both standalone modes with the same registered releases')
    origin = next(iter(source.values()))['origin']
    require(set(report) == {'schema', 'origin', 'failures', 'sites'} and report['schema'] == SCHEMA
            and report['origin'] in (None, origin)
            and all(r['origin'] == origin for r in repositories.values()),
            'Recovery drill has a different workflow origin or format')
    require(report['failures'] == [dict(case=key, check=value, rejected=True, control_passed=True)
                                   for key, value in CASES.items()], 'Unexpected recovery cases')
    # Rendering also checks ordered UTC observations, outcomes and restored hashes.
    page = recovery_page.render(report)
    pins = {}
    for key, reports, results in [('source', source, None), ('behavior', repositories, tests)]:
        site = project_site.render(reports, tests=results)
        row = report['sites'][key]
        pins[key] = sha(site['SHA256SUMS'])
        require(set(row) == {'manifest_sha256', 'file_count', 'checked_at', 'failed_at', 'restored_at',
                             'changed_file', 'original_sha256', 'altered_sha256', 'restored_sha256',
                             'restored_manifest_sha256', 'status', 'restored'}
                and row['manifest_sha256'] == pins[key] and row['file_count'] == len(site) - 1
                and row['original_sha256'] == sha(site['index.html']) and row['altered_sha256'] == sha(ALTERED),
                'Recovery drill does not match the standalone site')
        files.update({f'recovery/{key}/{name}': raw for name, raw in site.items()})
    raw = encode(report)
    files['recovery/index.html'] = page
    files['recovery/report.json'] = raw
    return dict(page='recovery/index.html', page_sha256=sha(page), path='recovery/report.json',
                sha256=sha(raw), manifests=pins)
