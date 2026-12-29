"""Publish the external onboarding trial with its own registry, plans and manifest."""
import re

from . import behavior, project_site, projects
from .core import BASE, DATA, DIGEST, decode, read, require, sha

NAME = 'onboarding'
PREFIX = NAME + '/'
ROOT = DATA / NAME


def inputs():
    pins = projects.registry(ROOT / 'projects')
    frozen = read(BASE / 'evidence/4a/selection.json')['projects']
    require(list(pins.values()) == frozen, 'Onboarding releases or scope changed after selection')
    plans = behavior.plans(pins, ROOT / 'behavior')
    selected = read(ROOT / 'observations.json')
    require(type(selected) is dict and selected.keys() == pins.keys()
            and all(isinstance(v, str) and re.fullmatch(DIGEST, v) for v in selected.values()),
            'Select one release observation for every trial project')
    return pins, plans, selected


def publish(files, site):
    """Admit only a complete standalone site reconstructed from the selected records."""
    pins, plans, selected = inputs()
    reports = project_site.restore(site)
    tests = project_site.restore_tests(site)
    require({key: row['project'] for key, row in reports.items()} == pins and plans.keys() == tests.keys(),
            'Trial site differs from the selected projects or plans')
    for key, plan in plans.items():
        behavior.unpack(tests[key], reports[key], plan)
        require(tests[key]['counts']['controls'] and tests[key]['counts']['cases'] >= 2,
                'Missing contrasting behavior control')
    expected = project_site.render(reports, tests=tests, collection=NAME, observations=selected)
    require(site == expected, 'Trial site differs from the reviewed collection')
    files.update({PREFIX + path: raw for path, raw in site.items()})
    return dict(path=PREFIX + 'catalog.json', sha256=sha(site['catalog.json']),
                page=PREFIX + 'index.html', page_sha256=sha(site['index.html']),
                manifest_sha256=sha(site['SHA256SUMS']), order=sorted(pins))


def verify_publication(files, catalog, where, expected):
    """Bind these bytes to the separately checked source and worker results of this attempt."""
    require(NAME in catalog and catalog[NAME]['manifest_sha256'] == expected
            and sha(files[PREFIX + 'SHA256SUMS']) == expected,
            'Missing or changed trial publication')
    reports = project_site.restore(files, PREFIX)
    require(all(row['origin'] == where for row in reports.values()), 'Wrong trial workflow attempt')


def checkpoint(collection, project, call, answers):
    """Link a matching trial to its immutable, independently replayable publication."""
    if collection != NAME:
        return None
    raw = (BASE / 'evidence/milestone-4b.json').read_bytes()
    require(sha(raw) == '0a53cde7821d8143581a0216e98a58836d1c888d895eb6c21fcb6013531eb99f',
            'Changed onboarding checkpoint')
    proof = decode(raw)
    saved = proof['projects'].get(project['id'])
    if not saved or saved['registration'] != project or saved['observation'] != call:
        return None
    if any(a['id'] != saved['replay'].get('answer_id') for a in answers):
        return None
    root = 'https://github.com/mfat/software-evidence/blob/57b4750d07d63a5c849c53f2743db5a0af2f35c6/evidence/'
    return proof['date'], root + 'milestone-4b.json', root + '4b/README.md'
