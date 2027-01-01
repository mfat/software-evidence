"""Which copy of this tool made a report, and whether that copy was changed.

The fingerprint covers every file that can change what a report or page says: all of
`portal/` and `handbook/`. Official releases are listed in `data/tool/releases.json`,
which is outside the fingerprint so a release can name its own files.

A tool cannot prove its own honesty. What a report says about the tool that made it is
the publisher's statement. A reviewer checks that statement from their own copy of the
tool: against the release list, or against the named commit in their own clone.
"""
from functools import lru_cache
import os
from pathlib import Path
import re

from . import inventory_git
from .core import BASE, DATA, DIGEST, OID, encode, read, require, sha

SCHEMA = 'software-evidence/tool-releases/1'
ROOTS = ('handbook', 'portal')
SKIP_DIRS = frozenset(('__pycache__', 'node_modules'))
SKIP_ENDS = ('.pyc', '.pyo', '.pyd', '.DS_Store')
VERSION = r'[0-9]{1,4}(\.[0-9]{1,4}){0,2}'
LIST = DATA / 'tool' / 'releases.json'
CAUTION = ('This is what the publisher’s copy of the tool reported about itself. A changed copy could '
           'report anything. The comparison with your own run is what checks the results.')


def _covered(name):
    parts = name.split('/')
    return not (SKIP_DIRS & set(parts[:-1])) and not parts[-1].endswith(SKIP_ENDS)


def _combine(digests):
    return sha(encode(dict(sorted(digests.items()))))


def fingerprint(base=BASE):
    """One SHA-256 over the name and content of every covered file in this copy."""
    digests = {}
    for root in ROOTS:
        for folder, dirs, names in os.walk(Path(base) / root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in names:
                path = Path(folder) / name
                rel = path.relative_to(base).as_posix()
                if _covered(rel) and path.is_file() and not path.is_symlink():
                    digests[rel] = sha(path.read_bytes())
    require(digests, 'No tool files found')
    return _combine(digests)


def fingerprint_at(commit, base=BASE):
    """The same fingerprint for a commit in this copy's Git history, or None when it is absent."""
    require(isinstance(commit, str) and re.fullmatch(OID, commit), 'Expected a full commit ID')
    base = Path(base)
    try:
        inventory_git._commit(base, commit)
        raw = inventory_git._git(base, 'ls-tree', '-rz', '--name-only', '--full-tree', commit, '--', *ROOTS)
    except ValueError:
        return None
    names = [n for n in raw.decode('utf-8', 'surrogateescape').split('\0') if n and _covered(n)]
    if not names or any('\n' in n for n in names):
        return None
    try:
        out = inventory_git._git(base, 'cat-file', '--batch',
                                 stdin=''.join(f'{commit}:{n}\n' for n in names).encode('utf-8', 'surrogateescape'))
    except ValueError:
        return None
    digests, at = {}, 0
    for name in names:
        end = out.find(b'\n', at)
        head = out[at:end].split(b' ') if end >= 0 else ()
        if len(head) != 3 or head[1] != b'blob':
            return None
        size = int(head[2])
        digests[name] = sha(out[end + 1:end + 1 + size])
        at = end + 1 + size + 1
    return _combine(digests)


def releases(path=LIST):
    """The official releases this copy knows, as {fingerprint: version}."""
    try:
        listed = read(path)
    except OSError:
        return {}
    require(type(listed) is dict and set(listed) == {'schema', 'releases'} and listed['schema'] == SCHEMA
            and type(listed['releases']) is list, 'Malformed tool release list')
    known, seen = {}, set()
    for row in listed['releases']:
        require(type(row) is dict and set(row) == {'version', 'sha256'}
                and isinstance(row['version'], str) and re.fullmatch(VERSION, row['version'])
                and isinstance(row['sha256'], str) and re.fullmatch(DIGEST, row['sha256'])
                and row['version'] not in seen and row['sha256'] not in known, 'Malformed tool release list')
        seen.add(row['version'])
        known[row['sha256']] = row['version']
    return known


def _head(base):
    """The checked-out commit when no covered file differs from it, otherwise None."""
    try:
        dirty = inventory_git._git(base, 'status', '--porcelain', '-z', '--untracked-files=all', '--', *ROOTS)
        commit = inventory_git._git(base, 'rev-parse', '--verify', 'HEAD').decode('ascii').strip()
    except (ValueError, UnicodeDecodeError):
        return None
    if dirty or not re.fullmatch(OID, commit):
        return None
    return commit


def identity(base=BASE, path=LIST):
    """What this copy says about itself: fingerprint, official release if any, unmodified commit if any."""
    mark = fingerprint(base)
    commit = _head(Path(base))
    if commit is not None and fingerprint_at(commit, base) != mark:
        commit = None
    return dict(sha256=mark, release=releases(path).get(mark), commit=commit)


@lru_cache(maxsize=1)
def current():
    return identity()


def valid(stated):
    return (type(stated) is dict and set(stated) == {'sha256', 'release', 'commit'}
            and isinstance(stated['sha256'], str) and bool(re.fullmatch(DIGEST, stated['sha256']))
            and (stated['release'] is None or (isinstance(stated['release'], str)
                                               and bool(re.fullmatch(VERSION, stated['release']))))
            and (stated['commit'] is None or (isinstance(stated['commit'], str)
                                              and bool(re.fullmatch(OID, stated['commit'])))))


def describe(stated):
    """A short label for a page. It repeats the publisher's statement and verifies nothing."""
    if stated is None:
        return 'not recorded'
    if not valid(stated):
        return 'malformed'
    if stated['release'] is not None:
        return f'official release {stated["release"]}'
    if stated['commit'] is not None:
        return f'unreleased version, commit {stated["commit"][:12]}'
    return 'a changed or unreleased copy'


def judge(stated, base=BASE, path=LIST):
    """Check a report's statement about its tool against this copy. Returns (level, what, detail)."""
    if stated is None:
        return ('cannot_check', 'The published report does not say which version of the tool made it',
                'It was made before that was recorded, or the entry was removed.')
    if not valid(stated):
        return ('difference', 'The published statement about the tool is malformed', '')
    mark, short = stated['sha256'], stated['sha256'][:12]
    version = releases(path).get(mark)
    if version is not None:
        return ('note', f'The publisher states official release {version} of the tool',
                f'Fingerprint {short} is in this copy’s release list. ' + CAUTION)
    if stated['release'] is not None:
        return ('difference', f'The publisher states official release {stated["release"]}, which this copy does not list with that fingerprint',
                f'Fingerprint {short}. Update your copy of the tool and repeat. If it still differs, the tool was changed.')
    if stated['commit'] is not None:
        there = fingerprint_at(stated['commit'], base)
        if there is None:
            return ('cannot_check', f'The publisher names tool commit {stated["commit"][:12]}, which your copy of the tool does not have',
                    'Fetch the full history of the official tool and repeat. If the commit is still missing, it is not an official version.')
        if there == mark:
            return ('note', f'The publisher states the unreleased tool at commit {stated["commit"][:12]}',
                    'That commit is in your copy of the tool and its files have this fingerprint. ' + CAUTION)
        return ('difference', 'The tool that made the published report was changed',
                f'Its fingerprint {short} does not match commit {stated["commit"][:12]} in your copy of the tool.')
    if mark == fingerprint(base):
        return ('note', 'The publisher’s tool has the same files as your copy', CAUTION)
    return ('difference', 'The published report was made by a changed or unknown version of the tool',
            f'Fingerprint {short} is not an official release in this copy and names no commit.')


def parser(actions):
    commands = actions.add_parser('tool', help='Show which version of this tool you have').add_subparsers(
        dest='operation', required=True)
    commands.add_parser('show', help='Fingerprint, official release and commit of this copy')
    release = commands.add_parser('release', help='Maintainer: list the current files as an official release')
    release.add_argument('version', help='For example 1 or 1.2')


def main(args):
    own = identity()
    if args.operation == 'release':
        require(re.fullmatch(VERSION, args.version), 'Use a version such as 1 or 1.2')
        known = releases()
        require(own['sha256'] not in known, f'These files are already release {known.get(own["sha256"])}')
        require(args.version not in known.values(), 'That version is already listed')
        rows = [dict(version=v, sha256=k) for k, v in known.items()] + [dict(version=args.version, sha256=own['sha256'])]
        LIST.parent.mkdir(parents=True, exist_ok=True)
        LIST.write_bytes(encode(dict(schema=SCHEMA, releases=rows)))
        print(f'release {args.version} {own["sha256"]}')
        if own['commit'] is None:
            print('Note: tool files differ from the checked-out commit. Commit them together with the list.')
        return 0
    print('fingerprint', own['sha256'])
    print('release    ', own['release'] or 'none: these files are not an official release')
    print('commit     ', own['commit'] or 'none: tool files differ from the checked-out commit, or this is not a Git clone')
    return 0
