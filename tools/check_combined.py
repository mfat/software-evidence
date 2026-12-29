"""Verify the combined Pages site against the full manifest digest recorded before upload."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import re
from threading import Lock
from time import sleep
from urllib.request import ProxyHandler, build_opener

from portal import deployed
from portal.core import DIGEST, encode, require, sha
from portal.refresh import _NoRedirect


MARKERS = {'.nojekyll', 'onboarding/.nojekyll', 'recovery/source/.nojekyll', 'recovery/behavior/.nojekyll'}
MAX_SITE = 1024**3


def inventory(raw, expected):
    require(len(raw) <= deployed.MAX_MANIFEST and sha(raw) == expected, 'Unexpected combined manifest')
    rows = raw.split(b'\n')
    require(rows.pop() == b'' and len(rows) <= 10000, 'Invalid combined inventory')
    # Hosts may suppress build markers. Exclude only these exact rows, then
    # reconstruct the original manifest to check order, multiplicity and presence.
    markers = dict.fromkeys(MARKERS, sha(b''))
    omitted = {f'{digest}  {name}'.encode() for name, digest in markers.items()}
    public = b''.join(line + b'\n' for line in rows if line not in omitted)
    files = deployed.manifest(public, sha(public))
    canonical = ''.join(f'{digest}  {name}\n' for name, digest in sorted((files | markers).items()))
    require(raw == canonical.encode(), 'Unexpected build markers')
    for prefix in ('onboarding', 'recovery/source', 'recovery/behavior'):
        require(prefix + '/SHA256SUMS' in files, 'Missing nested manifest')
    return files


def verify(base, expected, refresh, attempts=6):
    base = deployed._directory(base)
    require(re.fullmatch(DIGEST, expected) and re.fullmatch(r'[A-Za-z0-9._-]{1,96}', refresh),
            'Expected a manifest pin and refresh ID')
    require(1 <= attempts <= 6, 'Use one to six attempts')
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    lock = Lock()

    def consume(size):
        nonlocal remaining
        with lock:
            remaining -= size
            require(remaining >= 0, 'Combined publication is too large')

    def check(name):
        deployed._check(opener, base + name + suffix, name, files[name], consume=consume)

    for attempt in range(1, attempts + 1):
        suffix = f'?run={refresh}-{attempt}'
        remaining = MAX_SITE
        try:
            raw = deployed._check(opener, base + deployed.MANIFEST + suffix, deployed.MANIFEST, expected)
            files = inventory(raw, expected)
            with ThreadPoolExecutor(max_workers=6) as pool:
                list(pool.map(check, files))
            return dict(manifest_sha256=expected, public_files=len(files) + 1)
        except deployed._Pending:
            if attempt == attempts:
                raise ValueError('A public file is unavailable or differs from the build') from None
            # Pages can serve a mixture of two deployments while caches converge.
            # Discard the entire pass. The next request must start at the root pin.
            sleep(10 * attempt)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--expected', required=True)
    parser.add_argument('--refresh', required=True)
    args = parser.parse_args(argv)
    try:
        result = verify(args.base, args.expected, args.refresh)
    except (ValueError, OSError):
        raise SystemExit('Combined publication check failed.') from None
    print('COMBINED', encode(result).decode().rstrip())


if __name__ == '__main__':
    main()
