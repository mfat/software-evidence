"""Restore retained standalone Pages bytes using an independently saved SHA256SUMS digest."""
import argparse
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import deployed
from .core import PROJECT, decode, encode, require, sha
from .project_identity import timestamp
from .project_site import FORMAT


def _read(path, limit):
    require(not path.is_symlink() and path.is_file(), 'Missing or unsafe retained file')
    stat = path.stat()
    require(stat.st_nlink == 1 and stat.st_size <= limit, 'Linked or oversized retained file')
    return path.read_bytes()


def _contents(root, files):
    """Visit only expected directories, parents before children. Reject empty extras too."""
    entries = {}
    for name in files:
        path = Path(name)
        while path.name:
            entries.setdefault(path.parent, set()).add(path.name)
            path = path.parent
    for directory, names in sorted(entries.items()):
        path = root / directory
        require(not path.is_symlink() and path.is_dir()
                and {p.name for p in path.iterdir()} == names, 'Unexpected retained site layout')


def _catalog(raw, hashes):
    catalog = decode(raw)
    require(isinstance(catalog, dict) and catalog.get('schema') == FORMAT
            and isinstance(catalog.get('projects'), dict) and catalog['projects'],
            'Expected a standalone repository catalog')
    indexed = {'.nojekyll', 'catalog.json', 'index.html', deployed.MANIFEST}
    for key, row in catalog['projects'].items():
        require(re.fullmatch(PROJECT, key) and isinstance(row, dict)
                and isinstance(row.get('project'), dict) and row['project'].get('id') == key
                and isinstance(row.get('files'), dict)
                and {'index.html', 'agent.json', 'report.json'} <= row['files'].keys(),
                'Incomplete project catalog')
        for name, record in row['files'].items():
            path = key + '/' + name
            require(path in hashes and record == dict(path=path, sha256=hashes[path]),
                    'Catalog differs from retained manifest')
            indexed.add(path)
    require(indexed == hashes.keys(), 'Unexpected files in standalone site')


def restore(artifact, expected, out):
    """Copy only checked bytes. Never run the project or regenerate its reports."""
    root, out = Path(artifact), Path(out)
    deployed._new_target(out)
    require(root.absolute() == root.resolve() and not out.absolute().is_relative_to(root.absolute()),
            'Use separate ordinary artifact and output directories')
    _contents(root, ['receipt.json', 'site'])
    site = root / 'site'
    require(not site.is_symlink() and site.is_dir(), 'Missing retained site directory')
    raw = _read(site / deployed.MANIFEST, deployed.MAX_MANIFEST)
    hashes = deployed.manifest(raw, expected)
    hashes[deployed.MANIFEST] = expected
    _contents(site, hashes)

    receipt_raw = _read(root / 'receipt.json', 2 * deployed.MAX_MANIFEST)
    receipt = decode(receipt_raw)
    require(isinstance(receipt, dict), 'Invalid deployment receipt')
    canonical = dict(schema=deployed.SCHEMA, base=deployed._directory(receipt.get('base')),
                     checked_at=timestamp(receipt.get('checked_at')), manifest_sha256=expected,
                     files={k: v for k, v in hashes.items() if k != '.nojekyll'})
    require(receipt_raw == encode(canonical), 'Receipt differs from retained inventory')

    with TemporaryDirectory(dir=out.parent) as temp:
        stage = Path(temp) / 'site'
        remaining = 1024**3
        for name, digest in hashes.items():
            data = raw if name == deployed.MANIFEST else _read(site / name, min(remaining, deployed.MAX_FILE))
            require(sha(data) == digest, f'Retained file hash mismatch: {name}')
            if name == 'catalog.json':
                _catalog(data, hashes)
            if name != deployed.MANIFEST:
                remaining -= len(data)
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(data)
        deployed._new_target(out)
        stage.rename(out)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', required=True, type=Path)
    parser.add_argument('--expected', required=True, help='Retained SHA-256 of SHA256SUMS')
    parser.add_argument('--out', required=True, type=Path, help='New directory to restore')
    args = parser.parse_args(argv)
    receipt = restore(args.artifact, args.expected, args.out)
    print('Restored', receipt['manifest_sha256'], 'last checked', receipt['checked_at'])


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from None
