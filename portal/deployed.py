"""Check deployed standalone reports against a SHA256SUMS digest retained before upload."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import hashlib
from http.client import HTTPException
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Lock
from time import sleep
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

from .core import DIGEST, encode, require, sha
from .project_identity import now
from .refresh import _NoRedirect


SCHEMA = 'software-evidence/deployed/1'
MANIFEST = 'SHA256SUMS'
MAX_MANIFEST = 4 * 1024**2
MAX_FILE = 128 * 1024**2
_LABEL = r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?'


class _Pending(ValueError):
    """A deployment may still be propagating."""


def _directory(base):
    require(isinstance(base, str) and len(base) < 2048, 'Invalid site URL')
    if not base.endswith('/'):
        base += '/'
    match = re.fullmatch(rf'(?:https://(?:{_LABEL}\.)+[A-Za-z]{{2,63}}'
                         r'|http://127\.0\.0\.1(?::([1-9][0-9]{0,4}))?)/(?:[A-Za-z0-9._~-]{1,255}/)*', base)
    require(match and int(match[1] or '80') <= 65535 and not {'.', '..'} & set(base.split('/')),
            'Use an HTTPS directory or a local HTTP drill on 127.0.0.1')
    return base


def manifest(raw, expected):
    """Check the complete canonical inventory before requesting any of its paths."""
    require(isinstance(raw, bytes) and len(raw) <= MAX_MANIFEST and sha(raw) == expected,
            'Manifest differs from the independent SHA-256')
    names = {}
    rows = raw.split(b'\n')
    require(rows.pop() == b'' and len(rows) <= 10000, 'Invalid manifest length')
    for line in rows:
        match = re.fullmatch(rb'([0-9a-f]{64})  ([A-Za-z0-9_./-]{1,512})', line)
        require(match, 'Malformed manifest entry')
        name = match[2].decode('ascii')
        require(name.split('/')[0] != MANIFEST and (not names or name > next(reversed(names)))
                and (name == '.nojekyll' or all(part and not part.startswith('.') and len(part) <= 255
                                               for part in name.split('/'))),
                'Unsafe, duplicate or unordered manifest path')
        require(not any(parent.as_posix() in names for parent in Path(name).parents),
                'Manifest file conflicts with a directory')
        names[name] = match[1].decode('ascii')
    require({'catalog.json', 'index.html'} <= names.keys(), 'Incomplete site manifest')
    # The empty build marker is not a public report. Some hosts suppress dotfiles.
    if '.nojekyll' in names:
        require(names['.nojekyll'] == sha(b''), 'Unexpected build marker contents')
    return names


def _check(opener, url, name, expected, output=None, consume=None):
    digest = hashlib.sha256()
    inventory = bytearray()
    size = 0
    limit = MAX_MANIFEST if name == MANIFEST else MAX_FILE
    try:
        with opener.open(url, timeout=15) as response:
            require(response.status == 200 and response.geturl() == url, 'Unexpected deployment response')
            while chunk := response.read(128 * 1024):
                size += len(chunk)
                require(size <= limit, 'Oversized deployment response')
                digest.update(chunk)
                if name == MANIFEST:
                    inventory.extend(chunk)
                else:
                    consume(len(chunk))
                    if output:
                        output.write(chunk)
    except HTTPError as exc:
        exc.close()
        if 300 <= exc.code < 400:
            raise ValueError('Refused deployment redirect') from None
        raise _Pending(f'Deployed file unavailable: {name}') from None
    except (OSError, HTTPException):
        raise _Pending(f'Deployed file unavailable: {name}') from None
    if digest.hexdigest() != expected:
        raise _Pending(f'Deployed file hash mismatch: {name}')
    return bytes(inventory)


def _pass(opener, base, expected, suffix, stage):
    raw = _check(opener, base + MANIFEST + suffix, MANIFEST, expected)
    files = manifest(raw, expected)
    if stage:
        (stage / MANIFEST).write_bytes(raw)
    if files.pop('.nojekyll', None) and stage:
        (stage / '.nojekyll').touch(exist_ok=False)
    remaining = 1024**3
    lock = Lock()

    def consume(count):
        nonlocal remaining
        with lock:
            remaining -= count
            require(remaining >= 0, 'Deployed site exceeds 1 GiB')

    def check(name):
        if stage:
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
        with ((stage / name).open('xb') if stage else nullcontext()) as stream:
            _check(opener, base + name + suffix, name, files[name], stream, consume)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(check, files))
    files[MANIFEST] = expected
    return dict(schema=SCHEMA, base=base, manifest_sha256=expected, checked_at=now(), files=files)


def _new_target(path):
    require(not path.is_symlink() and not path.exists() and path.parent.is_dir()
            and path.absolute() == path.resolve(),
            'Use a new target under an existing directory without symlinks')


def verify(base, expected, *, attempts=1, refresh=None, keep=None):
    """Only a single complete matching pass can produce a receipt and retained copy."""
    base = _directory(base)
    require(isinstance(expected, str) and re.fullmatch(DIGEST, expected), 'Supply a retained SHA-256')
    require(type(attempts) is int and 1 <= attempts <= 6, 'Use one to six attempts')
    require(refresh is None or isinstance(refresh, str) and re.fullmatch(r'[A-Za-z0-9._-]{1,96}', refresh),
            'Invalid refresh ID')
    if keep is not None:
        keep = Path(keep)
        _new_target(keep)
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    for attempt in range(1, attempts + 1):
        suffix = f'?run={refresh}-{attempt}' if refresh else ''
        try:
            with (TemporaryDirectory(dir=keep.parent) if keep else nullcontext()) as tmp:
                stage = Path(tmp) / 'site' if tmp else None
                if stage:
                    stage.mkdir()
                receipt = _pass(opener, base, expected, suffix, stage)
                if stage:
                    _new_target(keep)
                    stage.rename(keep)
                return receipt
        except _Pending:
            if attempt == attempts:
                raise
            sleep(4 * attempt)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--expected', required=True, help='Retained SHA-256 of SHA256SUMS')
    parser.add_argument('--out', type=Path, help='Write a new receipt on a complete match')
    parser.add_argument('--keep', type=Path, help='Keep the exact verified site in a new directory')
    parser.add_argument('--attempts', type=int, default=1)
    parser.add_argument('--refresh', help='Optional cache-busting run ID')
    args = parser.parse_args(argv)
    if args.out:
        _new_target(args.out)
    if args.keep and args.out:
        require(not args.out.resolve().is_relative_to(args.keep.resolve()), 'Keep receipts outside the site')
    receipt = verify(args.base, args.expected, attempts=args.attempts, refresh=args.refresh, keep=args.keep)
    if args.out:
        with args.out.open('xb') as stream:
            stream.write(encode(receipt))
    print(receipt['checked_at'], len(receipt['files']), 'public files including SHA256SUMS match',
          receipt['manifest_sha256'])


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from None
