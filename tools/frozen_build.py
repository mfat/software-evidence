"""Rebuild the fixed release evidence with local inputs. No clock, Git or network calls."""
from importlib.metadata import version
from pathlib import Path
from platform import python_version
import sys
import re
from tempfile import TemporaryDirectory

from portal import core
from portal.core import BASE, DATA, encode, read, require, sha
from tools import verify_release_trial


LOCK = BASE / 'requirements-rehearsal.txt'
# The fixed output of the current generator. The 5B rehearsal keeps its own manifest in evidence/5b,
# which belongs to the candidate it recorded and is never rewritten.
FIXED = BASE / 'evidence/frozen.sha256'


def dependencies():
    entries = {}
    for line in LOCK.read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        match = re.fullmatch(r'([a-z0-9-]+)(?:\[format-nongpl\])?==([0-9.]+) --hash=sha256:[a-f0-9]{64}', line)
        require(match and match[1] not in entries, 'Invalid or duplicate wheel pin')
        name, pin = match.groups()
        require(version(name) == pin, 'Wrong installed version for ' + name)
        entries[name] = pin
    require({'pyyaml', 'jsonschema'} <= entries.keys(), 'Missing validator pins')
    return len(entries)


def rebuild(site):
    require(sys.version_info[:2] == (3, 12), 'Use Python 3.12 for the frozen build')
    count = dependencies()
    profiles = read(DATA / 'publishers.json')
    expected = FIXED.read_bytes()
    digest = core.build(site, *core.load(), profiles=profiles, with_releases=True)
    require((site / 'SHA256SUMS').read_bytes() == expected and digest == sha(expected),
            'Frozen files differ from the saved manifest')
    report = core.verify(site, sha(expected), trust=True, profiles=profiles)
    require(report['publisher_profile'] == report['pin'] == report['site'] == 'match'
            and report['reference_validator'] == 'pass', 'Incomplete verification')
    verify_release_trial.verify(site / 'releases')
    return dict(manifest_sha256=digest, files=len(expected.splitlines()), lock_sha256=sha(LOCK.read_bytes()),
                packages=count, python=python_version(), reference_validator='pass',
                publisher_profile='match', frozen_releases='match')


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        print('REBUILD', encode(rebuild(Path(tmp) / 'site')).decode().strip())
