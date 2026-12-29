"""Run python -B -m tools.declaration_trial for a disposable, unpublished TRUST.md trial."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import yaml

from portal import core, project_site, projects, trust
from portal.core import BASE, decode, encode, require, sha


KEY = 'window-notes'
BASE_URL = 'https://mfat.github.io/software-evidence/staging/'
URL = BASE_URL + KEY
PROFILE = dict(
    base_url=BASE_URL, license='NOASSERTION', last_reviewed='2026-12-29',
    produced_by=dict(humans=[dict(name='Robin Quill (fictional)', role='publisher')],
                     agents=[dict(name='Declaration trial', role='export', oversight='automated')]),
    governance=dict(source_of_truth='Local source report from a disposable Git repository.',
                    no_fabricated_citations=True, review_policy='Automated format and binding checks only.',
                    correction_policy='Correct the fixture and regenerate the unpublished report.',
                    conflict_of_interest='Synthetic publisher and repository for a local trial. No human review.'))


def fixture(root):
    root.mkdir()
    date = '2026-12-01T00:00:00Z'
    env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'WINDIR') if k in os.environ}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
               GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)

    def git(*args):
        return subprocess.run(['git', '-c', 'user.name=Trial', '-c', 'user.email=trial@example.invalid', *args],
                              cwd=root, env=env, capture_output=True, check=True, timeout=30).stdout.strip().decode()

    git('init', '--quiet', '--template=', '--object-format=sha1', '--initial-branch=main')
    (root / 'src').mkdir()
    for revision in ('v1', 'development'):
        (root / 'src/notes.py').write_bytes(
            b'from pathlib import Path\nPath(__file__).with_suffix(".executed").touch()\n'
            b'raise RuntimeError("This source must never run")\n' + f'# {revision}\n'.encode())
        git('add', 'src/notes.py')
        git('commit', '-qm', revision)
        if revision == 'v1':
            git('tag', revision)
    return git('rev-parse', 'v1'), git('rev-parse', 'HEAD')


def cli(*args, reject=None):
    result = subprocess.run([sys.executable, '-B', '-m', 'portal', 'projects', *args], cwd=BASE,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
    if reject:
        require(result.returncode == 1 and result.stderr.startswith(b'ValueError '),
                f'Expected a validation failure for {reject}')
    else:
        require(result.returncode == 0, f'projects {args[0]} failed')
    return result.stdout


def inspect(raw, record, pin):
    trust.check_report_declaration(raw, pin, record, PROFILE)
    body = yaml.safe_load(raw.split(b'---\n')[1])
    digest = sha(record)
    subject = dict(id='s-' + digest, type='evidence-record', identifier=URL + '/index.html',
                   snapshot=dict(identifier=URL + '/report.json', digest=dict(algorithm='sha-256', value=digest)))
    require(all(body[k] == PROFILE[k] for k in PROFILE if k != 'base_url')
            and body['trust_md_version'] == '0.4' and body['assessments'] == []
            and body['canonical'] == URL + '/trust.md' and body['subjects'] == [subject]
            and body['companions'] == {'claim_records': urlsplit(URL).path + '/report.json'},
            'Unexpected publisher, URL, subject, digest or assessment')


def mutations(site, files, check):
    # Start every case from the original bytes. Repair both local hash lists before checking.
    raw, record = (files[KEY + '/' + name] for name in ('trust.md', 'report.json'))
    changed = decode(record)
    changed['observed_at'] = changed['snapshot']['checked_at'] = '2026-12-02T00:00:00+00:00'
    # A valid v0.4 assessment is still outside the scope of this export.
    assessment = dict(id=URL + '/trial/1', series_id=URL + '/trial', version='1', subject='s-' + sha(record),
                      assessed_by=dict(humans=[], agents=[]), protocol=dict(identifier=URL + '/protocol', version='1'),
                      assessed_at='2026-12-01T00:00:00Z', review_status='unreviewed', independence='not-declared',
                      status='active', limitations=['Synthetic mutation only.'])
    cases = dict(
        publisher=raw.replace(b'Robin Quill', b'Morgan Reed'),
        governance=raw.replace(b'Automated format and binding checks only.', b'Not reviewed.'),
        url=raw.replace(b'/staging/', b'/other/'),
        digest=raw.replace(sha(record).encode(), b'0' * 64),
        version=raw.replace(b'trust_md_version: "0.4"', b'trust_md_version: "0.3"'),
        assessment=raw.replace(b'assessments: []', b'assessments: ' + encode([assessment]).strip()),
        placeholder=raw.replace(b'Robin Quill (fictional)', b'REPLACE ME'),
        report=raw)
    for label, payload in cases.items():
        # For the changed report, rebuild every dependent page and retain the stale declaration.
        trial = (project_site.render({KEY: projects.validate(changed)}, profiles={KEY: PROFILE})
                 if label == 'report' else files.copy())
        require(payload != trial[KEY + '/trust.md'], 'Ineffective mutation ' + label)
        trial[KEY + '/trust.md'] = payload
        catalog = decode(trial['catalog.json'])
        catalog['projects'][KEY]['files']['trust.md']['sha256'] = sha(payload)
        trial['catalog.json'] = encode(catalog)
        trial['SHA256SUMS'] = core.inventory(trial)
        core.write_tree(site, trial, project_site.FORMAT)
        cli(*check, reject=label)
    return sorted(cases)


def trial(root):
    clone, registry, site, profiles = (root / name for name in ('source', 'registry', 'site', 'profiles.json'))
    release, branch = fixture(clone)
    pin = decode(cli('add', 'CanopyFixture/' + KEY, '--tag', 'v1', '--root', 'src',
                     '--registry', registry, '--git', clone))['project']
    local = ('--git', f'{KEY}={clone}')
    build = ('build', '--registry', registry, *local, '--out', site)
    check = ('check', '--registry', registry, '--site', site)
    cli(*build)
    require('declarations' not in decode(cli(*check)) and not any(p.name.lower() == 'trust.md'
            for p in site.rglob('*')), 'Default export issued a declaration')
    profiles.write_bytes(encode({KEY: dict(PROFILE, base_url='https://example.invalid/')}))
    cli(*build, '--profiles', profiles, reject='placeholder profile')
    profiles.write_bytes(encode({KEY: PROFILE}))
    cli(*build, '--profiles', profiles)
    files = core._read_tree(site, project_site.FORMAT)
    manifest = sha(files['SHA256SUMS'])
    check += ('--profiles', profiles)
    replay = decode(cli(*check, '--expected', manifest, '--replay', *local))
    raw, record = (files[KEY + '/' + name] for name in ('trust.md', 'report.json'))
    report = decode(record)
    require(replay['declarations'] == dict(projects=[KEY], reference_validator='pass', publisher='match',
            urls='match', report_digests='match', assessments=0), 'Incomplete declaration checks')
    require(replay['site'] == replay['git'] == replay['manifest_pin'] == 'match' and replay['projects'] == [KEY]
            and report['runtime'] == 'not_run' and release != branch
            and report['release']['commit'] == release and report['branch']['commit'] == branch,
            'Wrong release, branch or replay scope')
    inspect(raw, record, pin)
    cli(*check)  # Same successful control as the negative cases, without the independent manifest pin.
    rejected = mutations(site, files, check)
    require(not (clone / 'src/notes.executed').exists(), 'Fixture source ran')
    return dict(project=KEY, publication='withheld', default_declaration=False,
                publisher='synthetic', declarations=replay['declarations'], license=PROFILE['license'],
                release=release, branch=branch, runtime=report['runtime'], replay=replay['git'],
                manifest_pin=replay['manifest_pin'], rejected=rejected,
                placeholder_profile='rejected', manifest_sha256=manifest, profile_sha256=sha(profiles.read_bytes()),
                declaration_sha256=sha(raw), report_sha256=sha(record))


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        result = trial(Path(tmp))
    sys.stdout.buffer.write(encode(result))
