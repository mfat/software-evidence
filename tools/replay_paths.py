"""Compare each deployed path page and record, then reproduce both Git revisions."""
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from portal import inventory_git as git, project_identity as identity, project_paths, projects
from portal.core import BASE, DATA, DIGEST, decode, encode, require, sha
from tools import check_paths, replay_answers


def fingerprints(manifest, selections):
    expected = {f'projects/{key}/path.{ext}' for key in selections for ext in ('json', 'html')}
    hashes = {}
    for line in manifest.splitlines():
        if '/path.' not in line:
            continue
        digest, _, path = line.partition('  ')
        require(path in expected and path not in hashes and re.fullmatch(DIGEST, digest),
                'Unexpected or duplicate path fingerprint')
        hashes[path] = digest
    require(hashes.keys() == expected, 'Missing published path fingerprint')
    return hashes


def verify(report, clone, key, digest, where, record):
    # Assemble the command locally. The recipe in the published page is only text.
    command = [sys.executable, '-B', '-S', '-m', 'portal', 'projects', 'verify-path',
               '--project', key, '--report', str(report), '--git', str(clone), '--expected', digest,
               '--publication', f"{where['repo']}@{where['run']}.{where['attempt']}"]
    result = subprocess.run(command, cwd=BASE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            check=True, timeout=420)
    verdict = decode(result.stdout)
    checks = dict(internal_consistency='match', independent_digest='match', source_replay='match',
                  behavioral_replay='not_applicable', expectation='not_applicable')
    require(verdict['sha256'] == digest and verdict['verification'] == checks
            and verdict['registry'] == verdict['publication_check'] == 'match'
            and verdict['pin'] == record['project'] and encode(verdict['origin']) == encode(where),
            'Incomplete publication or source replay checks')
    fields = ('question', 'result', 'steps', 'operation', 'argument_index_base',
              'limits', 'runtime', 'review', 'dependencies')
    require(all(encode(verdict[k]) == encode(record[k]) for k in fields),
            'Path replay differs from the publication')
    print('Reproduced', key, len(record['steps']), 'steps, HTML, JSON and Git agree,',
          record['review']['state'], 'path.json SHA-256', digest, flush=True)


def replay(pins, selections, where, manifest):
    hashes = fingerprints(manifest, selections)

    def get(path):
        raw = replay_answers.download(path, hashes[path], where, path_file=True)
        require(sha(raw) == hashes[path], 'Published path digest mismatch')
        return raw

    for key, selection in selections.items():
        pin = pins[key]
        name = f'projects/{key}/path.json'
        raw = get(name)
        record = decode(raw)
        require(encode(record) == raw and record['schema'] == project_paths.SCHEMA
                and encode(record['origin']) == encode(where) and record['project'] == pin
                and encode(record['selection']) == encode(selection), 'Wrong publication, release or question')
        snapshot = projects._snapshot(pin, record['snapshot'])
        commit = snapshot['commit']
        require(commit == record['review']['commit'] and snapshot['branch'] == record['review']['branch'],
                'Wrong branch comparison')
        check_paths.compare(get(f'projects/{key}/path.html'), record)
        with TemporaryDirectory(prefix='path-check-') as tmp:
            report, clone = Path(tmp) / 'path.json', Path(tmp) / 'release.git'
            report.write_bytes(raw)
            replay_answers.clone_tag(clone, pin)
            if commit != pin['commit']:
                git._git(clone, 'fetch', '--depth=1', '--no-tags', '--no-recurse-submodules',
                         '--no-write-fetch-head', '--no-auto-maintenance',
                         'https://github.com/' + pin['repo'] + '.git', commit, fetch=True)
            verify(report, clone, key, hashes[name], where, record)


def main():
    require(os.environ.get('GITHUB_JOB') == 'replay-answers', 'Wrong workflow job')
    where = identity.origin()
    identity.check_revision(where)
    pins = projects.registry(DATA / 'projects')
    replay(pins, project_paths.selections(pins, DATA / 'paths'), where, os.environ['EXPECTED'])


if __name__ == '__main__':
    main()
