"""Read the finished 4A stage, outside the tested checkout. Never import the generator or targets."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return sha256(raw).hexdigest()


def inventory(revision, pin, language):
    files, calls = revision['files'], revision['calls']
    skipped = Counter(f['skip'] for f in files if f['skip'])
    matches = sum(c['observation'] is not None for c in calls)
    counts = dict(files=len(files), read=len(files) - sum(skipped.values()), skipped=sum(skipped.values()),
                  calls=len(calls), matched=matches, unresolved=len(calls) - matches)
    require(counts == revision['counts'] and counts['read'] > 0, 'Empty or inconsistent inventory')
    require(any(f['language'] == language and not f['skip'] for f in files)
            and all(any(f['path'].startswith(root + '/') for root in pin['roots']) for f in files),
            'Wrong language or source root')
    raw = (json.dumps(revision, sort_keys=True, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    return dict(commit=revision['commit'], counts=counts, skipped=dict(skipped), inventory_sha256=digest(raw))


def summarize(stage, mode):
    require(mode in ('online', 'offline'), 'Choose online or offline')
    protocol = Path(__file__).with_name('selection.json')
    selection = read(protocol)
    generator, registry, site = (stage / name for name in ('generator', 'registry', 'site'))

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=generator, text=True).strip()

    selected = selection['generator']
    require(git('rev-parse', 'HEAD') == selected['revision'] and not git('status', '--porcelain')
            and git('rev-parse', 'HEAD:portal') == selected['portal_tree']
            and git('rev-parse', 'HEAD:PROJECTS.md') == selected['guide_blob'], 'Checkout mismatch')
    pins = {p['id']: p for p in selection['projects']}
    require({p.name for p in registry.iterdir()} == {k + '.json' for k in pins}, 'Unexpected registration')
    expected = {'.nojekyll', 'catalog.json', 'index.html', 'SHA256SUMS'}
    expected.update(k + '/' + f for k in pins for f in ('report.json', 'agent.json', 'index.html'))
    paths = list(site.rglob('*'))
    require(not any(f.is_symlink() for f in paths)
            and {f.relative_to(site).as_posix() for f in paths if f.is_file()} == expected, 'Unexpected site files')
    hashes = {name: digest((site / name).read_bytes()) for name in sorted(expected)}
    manifest = ''.join(f'{value}  {name}\n' for name, value in hashes.items() if name != 'SHA256SUMS')
    require((site / 'SHA256SUMS').read_bytes() == manifest.encode(), 'Manifest mismatch')
    check = read(stage / 'check.json')
    require(check['site'] == 'match' and check['projects'] == sorted(pins)
            and check['git'] == ('match' if mode == 'online' else 'not_run'), 'Unconfirmed site')
    if mode == 'online':
        replay = {item['project']: item['verification']['source_replay'] for item in check['verified']}
        require(replay == {k: 'match' for k in pins}, 'Incomplete replay')
    catalog = read(site / 'catalog.json')['projects']
    require(set(catalog) == set(pins), 'Unexpected catalog entries')
    projects = {}
    for key, pin in pins.items():
        config = registry / (key + '.json')
        report = read(site / key / 'report.json')
        require(pin == read(config) == report['project'] == catalog[key]['project']
                and pin['commit'] == report['release']['commit']
                and report['snapshot']['commit'] == report['branch']['commit'], 'Project drift')
        require(report['runtime'] == 'not_run' and report['declaration'] == 'not_issued'
                and report['origin'] is None, 'Unexpected execution, declaration or publisher')
        if mode == 'offline':
            require(report['snapshot']['branch'] == 'HEAD' and report['snapshot']['latest_tag'] is None,
                    'Local comparison should not report release currency')
        projects[key] = dict(registration_sha256=digest(config.read_bytes()), snapshot=report['snapshot'],
                             runtime=report['runtime'], declaration=report['declaration'],
                             generator_sha256=report['generator']['sha256'], scanner=report['scanner'],
                             **{part: inventory(report[part], pin, selection['languages'][key])
                                for part in ('release', 'branch')})
    return dict(schema='software-evidence/onboarding-result/1', mode=mode, selection_sha256=digest(protocol.read_bytes()),
                revision=selected['revision'], python=platform.python_version(), git=git('--version'),
                platform=sys.platform + '/' + platform.machine(), checkout_clean_after=True,
                site_check=check['site'], git_replay=check['git'], projects=projects, files=hashes)


if __name__ == '__main__':
    print(json.dumps(summarize(Path(sys.argv[1]), sys.argv[2]), sort_keys=True, separators=(',', ':')))
