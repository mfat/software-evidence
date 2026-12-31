"""Pinned publisher scope, separate from the general Git reader."""

import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .inventory_git import _bounded_files, _commit, _git, _oid, _selected_entries

_PROJECTS = {'sshpilot': 'mfat/sshpilot', 'flickterm': 'mfat/flickterm'}
_ROOTS = {'sshpilot': ('src/sshpilot', 'run.py'), 'flickterm': ('src', 'plugin-api')}


@contextmanager
def repositories(data: dict, snapshot: dict, *, fetch: bool = False, local: dict | None = None):
    """Yield local clones or temporary bare repositories for both exact revisions."""
    if fetch == (local is not None):
        raise ValueError('Provide either explicit local clones or a workflow fetch')
    if fetch and os.environ.get('GITHUB_ACTIONS') != 'true':
        raise ValueError('Remote inventory fetch is restricted to GitHub Actions')
    keys = set(data['projects'])
    if not keys or not keys.issubset(_PROJECTS) or (not fetch and set(local) != keys):
        raise ValueError('Inventory needs one clone per supported project')
    targets = {}
    for key in sorted(keys):
        project = data['projects'][key]
        if project['repo'] != _PROJECTS[key]:
            raise ValueError(f'Unexpected repository for {key}')
        targets[key] = sorted({_oid(project['commit']), _oid(snapshot[key]['main_sha'])})
    with TemporaryDirectory(prefix='evidence-inventory-') as scratch:
        repos = {}
        for key, commits in targets.items():
            if fetch:
                root = Path(scratch) / key
                root.mkdir()
                _git(root, 'init', '--bare', '--template=', '--object-format=sha1', '-q')
                _git(
                    root,
                    'fetch',
                    '--depth=1',
                    '--no-tags',
                    '--no-recurse-submodules',
                    '--no-write-fetch-head',
                    '--no-auto-maintenance',
                    'https://github.com/' + _PROJECTS[key] + '.git',
                    *commits,
                    fetch=True,
                )
            else:
                root = Path(local[key]).resolve()
                if not root.is_dir():
                    raise ValueError(f'Local clone missing for {key}')
            for commit in commits:
                _commit(root, commit)
            repos[key] = root
        yield repos


def _in_scope(path, project):
    parts = path.split('/')
    if any(p in {'tests', 'test', 'scripts'} for p in parts[:-1]):
        return False
    if project == 'sshpilot':
        return path == 'run.py' or (path.startswith('src/sshpilot/') and path.endswith('.py'))
    return path.startswith(('src/', 'plugin-api/')) and path.endswith(('.c', '.h'))


def _entries(root, commit, project):
    return _selected_entries(root, commit, _ROOTS[project], lambda path: _in_scope(path, project))


def source_files(directory: Path, commit: str, project: str):
    """Yield (relative path, Git blob ID, source bytes or None, reason for skip)."""
    if project not in _PROJECTS:
        raise ValueError('Unsupported inventory project')
    root = Path(directory).resolve()
    _commit(root, commit)
    yield from _bounded_files(root, _entries(root, commit, project))
