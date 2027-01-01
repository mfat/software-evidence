"""List official tool releases that have no Git tag yet, with the commit each tag belongs on.

Prints one line per missing tag: `tool-VERSION COMMIT`. It creates nothing. The commit is the
first one that lists the release and whose tool files have exactly the listed fingerprint.
An existing tag is never moved.
"""
import sys
from pathlib import Path

from portal import core, inventory_git, tool

LISTED = 'data/tool/releases.json'


def _listed_at(base, commit, listed):
    try:
        raw = core.decode(inventory_git._git(base, 'show', f'{commit}:{listed}'))
        return {r['version']: r['sha256'] for r in raw['releases']}
    except (ValueError, KeyError, TypeError):
        return {}


def find(version, mark, base=core.BASE, listed=LISTED):
    """The first commit that lists this release and carries exactly its files, or None."""
    base = Path(base)
    history = inventory_git._git(base, 'log', '--format=%H', '--', listed).decode('ascii').split()
    for commit in reversed(history):
        if _listed_at(base, commit, listed).get(version) == mark and tool.fingerprint_at(commit, base) == mark:
            return commit
    return None


def tagged(base, name):
    try:
        return inventory_git._git(base, 'rev-parse', '--verify', '--quiet', f'refs/tags/{name}^{{commit}}').decode('ascii').strip()
    except ValueError:
        return None


def missing(base=core.BASE, path=tool.LIST, listed=LISTED):
    rows, problems = [], []
    for mark, version in tool.releases(path).items():
        name = f'tool-{version}'
        commit, there = find(version, mark, base, listed), tagged(Path(base), name)
        if commit is None:
            problems.append(f'{name}: no commit lists this release with matching tool files')
        elif there is None:
            rows.append((name, commit))
        elif there != commit:
            problems.append(f'{name}: the tag is on {there[:12]}, the release files first appear in {commit[:12]}. Left as it is')
    return rows, problems


if __name__ == '__main__':
    rows, problems = missing()
    for name, commit in rows:
        print(name, commit)
    for line in problems:
        print(line, file=sys.stderr)
    sys.exit(1 if problems else 0)
