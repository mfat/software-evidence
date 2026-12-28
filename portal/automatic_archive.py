"""Read an append-only receipt branch as data. Publish from a private bare repository."""
from base64 import b64encode
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .core import OID, decode, encode, require, sha


_LOCAL = 'refs/remotes/origin/evidence-history'
_REMOTE = 'refs/heads/evidence-history'
_URL = 'https://github.com/mfat/software-evidence.git'
_LIMIT = 16 * 1024
_MAX_BYTES = 128 * 1024**2
_MAX_RECORDS = 32768
_ZERO = '0' * 40


def _git(root, *args, data=b'', token=None):
    # Never inherit Git tracing, credential helpers, proxies, hooks or repository selectors.
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', HOME=str(root), GIT_TERMINAL_PROMPT='0',
               GIT_NO_LAZY_FETCH='1', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ALLOW_PROTOCOL='', GIT_OPTIONAL_LOCKS='0')
    if token is not None:
        # Auth is scoped to GitHub, only in a fresh bare repo, never on the command line.
        auth = b64encode(('x-access-token:' + token).encode()).decode()
        env.update(GIT_ALLOW_PROTOCOL='https', GIT_CONFIG_COUNT='1',
                   GIT_CONFIG_KEY_0='http.https://github.com/.extraHeader',
                   GIT_CONFIG_VALUE_0='Authorization: Basic ' + auth)
    try:
        return subprocess.run(['git', '--no-replace-objects', '-c', 'http.followRedirects=false',
                               *args], cwd=root, env=env, input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=90, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError('History Git operation failed') from None


def _identity(item):
    require(isinstance(item, dict) and item.get('project') in ('sshpilot', 'flickterm')
            and all(type(item.get(k)) is int and 0 < item[k] < 10**18 for k in ('run','attempt')),
            'Invalid receipt identity')
    return item['project'], item['run'], item['attempt']


def _additions(root, tip, pin):
    # Require exactly one root followed by a linear chain. Reject shallow histories.
    require(_git(root, 'rev-parse', '--is-shallow-repository').strip() == b'false',
            'Full history required')
    commits = []
    for line in _git(root, 'rev-list', '--reverse', '--parents', f'-n{_MAX_RECORDS+1}', tip).splitlines():
        commit, *parents = line.split()
        require(parents == commits[-1:], 'History must have one root and no merges')
        commits.append(commit)
    require(commits and commits[-1] == tip.encode() and len(commits) <= _MAX_RECORDS
            and (not pin or pin.encode() in commits), 'Missing history checkpoint or invalid chain')

    # Include tree entries (-t), even empty directories. Each commit changes only
    # the records directory and adds at least one new regular, non-executable file.
    raw = _git(root, 'diff-tree', '--stdin', '--root', '--raw', '--no-abbrev', '--no-renames',
               '-r', '-t', '-z', data=b'\n'.join(commits) + b'\n')
    fields = iter(raw.split(b'\0'))
    files = {}
    header = next(fields, None)
    for index, commit in enumerate(commits):
        require(header == commit, 'Missing history commit')
        folder = next(fields, b'')
        require(next(fields, None) == b'records' and
                (folder.startswith(b':040000 040000 ') and folder.endswith(b' M') if index else
                 folder.startswith(b':000000 040000 ') and folder.endswith(b' A')),
                'Expected only the records tree')
        # A batch starts with the tree change and ends before the next commit ID.
        count = 0
        while True:
            header = next(fields, None)
            if header is None or not header.startswith(b':'):
                break
            name = next(fields, b'')
            match = re.fullmatch(rb'records/([a-f0-9]{64})[.]json', name)
            require(match and re.fullmatch(rb':000000 100644 0{40} [a-f0-9]{40} A', header)
                    and name not in files, 'History must only add canonical receipt paths')
            files[name] = header.split()[3]
            count += 1
        require(count and len(files) <= _MAX_RECORDS, 'Empty or excessive history')
    require(header == b'' and next(fields, None) is None, 'Unexpected history data')
    return files


def _read(root):
    checkpoint = root/'data/evidence-history-pin.txt'
    pin = checkpoint.read_text(encoding='ascii').strip() if checkpoint.is_file() else os.environ.get('EVIDENCE_HISTORY_PIN','')
    require(not pin or re.fullmatch(OID, pin), 'Invalid history checkpoint')
    ref = _git(root, 'for-each-ref', '--format=%(objectname) %(refname)', _LOCAL).strip()
    if not ref:
        require(not pin, 'Missing pinned history')
        return None, [], {}
    tip, name = ref.decode('ascii').split()
    require(name == _LOCAL and re.fullmatch(OID, tip), 'Invalid history ref')
    files = _additions(root, tip, pin)
    ids = b'\n'.join(files.values()) + b'\n'
    # Check sizes before requesting any contents, including historical receipts.
    sizes = _git(root, 'cat-file', '--batch-check', data=ids).splitlines()
    require(len(sizes) == len(files), 'Missing receipt size')
    for oid, line in zip(files.values(), sizes):
        require(line.startswith(oid + b' blob ') and 0 < int(line.split()[2]) <= _LIMIT,
                'Expected a bounded receipt blob')
    require(sum(int(line.split()[2]) for line in sizes) <= _MAX_BYTES, 'Archive too large')
    raw = _git(root, 'cat-file', '--batch', data=ids)
    seen, items, pos = set(), [], 0
    for path, line in zip(files, sizes):
        require(raw.startswith(line + b'\n', pos), 'Receipt object mismatch')
        pos += len(line) + 1
        body = raw[pos:pos+int(line.split()[2])]
        pos += len(body) + 1
        require(raw[pos-1:pos] == b'\n' and path == b'records/' + sha(body).encode() + b'.json',
                'Receipt digest mismatch')
        try:
            item = decode(body)
            canonical = encode(item)
        except (ValueError, RecursionError):
            raise ValueError('Invalid history JSON') from None
        key = _identity(item)
        require(canonical == body and key not in seen, 'Noncanonical or duplicate receipt')
        seen.add(key)
        items.append(item)
    require(pos == len(raw), 'Unexpected receipt data')
    return tip, items, files


def read_archive(root: Path) -> tuple[str | None, list[dict]]:
    tip, items, _ = _read(root)
    return tip, items


def _publish(repo, old, new, token):
    advertised = _git(repo, 'ls-remote', '--refs', _URL, _REMOTE, token=token)
    expected = f'{old}\t{_REMOTE}\n'.encode() if old else b''
    require(advertised == expected, 'History changed since checkout')
    if old != new:
        # Compare the push advertisement too, including a concurrent deletion.
        # receive-pack checks this same old ID again while updating its ref.
        hook = repo/'hooks'/'pre-push'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\nread -r src new dst old || exit 1\n'
                        f'test "$dst" = "{_REMOTE}" && test "$old" = "{old or _ZERO}"\n')
        hook.chmod(0o700)
        _git(repo, 'push', '--porcelain', _URL, f'{new}:{_REMOTE}', token=token)


def append_batch(root: Path, receipts: list[dict], *, token: str) -> str:
    """Publish prevalidated receipts. Repeating an identical batch is a no-op."""
    require(isinstance(token, str) and re.fullmatch(r'[a-zA-Z0-9_.-]{1,1024}', token),
            'Missing or invalid history credential')
    require(isinstance(receipts, list) and receipts, 'Expected receipts')
    old, prior, files = _read(root)
    known = {_identity(item): encode(item) for item in prior}
    batch, additions = set(), {}
    for item in receipts:
        key, body = _identity(item), encode(item)
        require(key not in batch and len(body) <= _LIMIT, 'Duplicate or oversized receipt')
        batch.add(key)
        if key in known:
            require(known[key] == body, 'Conflicting receipt for an existing run')
            continue
        path = b'records/' + sha(body).encode() + b'.json'
        require(path not in files and path not in additions, 'Receipt already exists')
        additions[path] = body
    require(len(files) + len(additions) <= _MAX_RECORDS and
            sum(map(len, known.values())) + sum(map(len, additions.values())) <= _MAX_BYTES,
            'History limit reached')

    # Isolate the authenticated transport from checkout-local configuration, refs
    # and hooks. Only existing objects are shared, never the index or worktree.
    with TemporaryDirectory(prefix='receipt-writer-') as home:
        repo = Path(home)
        _git(repo, 'init', '--bare', '--template=', '--object-format=sha1', '-q')
        objects = _git(root, 'rev-parse', '--path-format=absolute', '--git-path', 'objects')
        require(objects.startswith(b'/') and objects.count(b'\n') == 1, 'Invalid object store')
        (repo/'objects/info/alternates').write_bytes(objects)
        tip = old
        if additions:
            for name, body in additions.items():
                files[name] = _git(repo, 'hash-object', '-w', '--stdin', data=body).strip()
            rows = b''.join(b'100644 blob ' + oid + b'\t' + path.split(b'/')[1] + b'\n'
                            for path, oid in sorted(files.items()))
            folder = _git(repo, 'mktree', data=rows).strip()
            tree = _git(repo, 'mktree', data=b'040000 tree ' + folder + b'\trecords\n').strip()
            parent = ['-p', old] if old else []
            tip = _git(repo, '-c', 'user.name=github-actions[bot]', '-c',
                       'user.email=41898282+github-actions[bot]@users.noreply.github.com',
                       'commit-tree', tree.decode(), *parent, '-m', 'Archive evidence receipts').decode().strip()
        _publish(repo, old, tip, token)
        return tip
