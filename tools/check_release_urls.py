"""Check every immutable Pages URL against one or more saved local release manifests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
import re
from time import sleep
from urllib.error import HTTPError
from urllib.request import build_opener

from portal import project_identity
from portal.refresh import _NoRedirect
from portal.core import DIGEST, decode, encode, require, sha


MAX_BYTES = 16 * 1024 * 1024
DOCUMENTS = {'record.json', 'answer.json', 'plan.json', 'result.json', 'source.json',
             'request.json', 'reply.json', 'report.json'}
FILES = DOCUMENTS | {'index.html'}


def _manifests(paths):
    expected, digests = {}, []
    for path in paths:
        raw = Path(path).read_bytes()
        manifest = decode(raw)
        require(type(manifest) is dict and encode(manifest) == raw and set(manifest) == {'schema', 'files'}
                and manifest['schema'] == 'software-evidence/release-manifest/1'
                and type(manifest['files']) is dict and manifest['files'], 'Invalid release manifest')
        groups = {}
        for name, digest in manifest['files'].items():
            hit = re.fullmatch(rf'versions/({DIGEST})/([^/]+)', name)
            require(hit and hit[2] in FILES and isinstance(digest, str) and re.fullmatch(DIGEST, digest),
                    'Unexpected release path or digest')
            groups.setdefault(hit[1], set()).add(hit[2])
            require(expected.setdefault(name, digest) == digest, f'Conflicting digests for {name}')
        require(all(group == FILES for group in groups.values()), 'Incomplete release manifest')
        digests.append(sha(raw))
    require(digests, 'Provide a retained manifest')
    return expected, digests


class _Links(HTMLParser):
    """Never turn a link from the network into a request."""
    def __init__(self, raw):
        super().__init__()
        self.links = set()
        self.feed(raw.decode('utf-8'))
        self.close()

    def handle_starttag(self, tag, attrs):
        hrefs = [value for name, value in attrs if name == 'href']
        require(tag != 'base' and not any(name in ('src', 'srcset') for name, _ in attrs),
                'Unexpected external resource')
        if tag == 'a' or hrefs:
            require(tag == 'a' and len(hrefs) == 1, 'Invalid link')
            self.links.add(hrefs[0])


def _fetch(opener, base, name, digest, refresh_id):
    for attempt in range(1, 4):
        suffix = f'?run={refresh_id}-{attempt}' if refresh_id else ''
        url = base + name + suffix
        try:
            with opener.open(url, timeout=15) as response:
                require(response.status == 200 and response.geturl() == url, f'Unexpected response for {name}')
                raw = response.read(MAX_BYTES + 1)
            require(len(raw) <= MAX_BYTES, f'Oversized response for {name}')
            actual = sha(raw)
            if actual == digest:
                return actual, raw
        except HTTPError as exc:
            exc.close()
            require(not 300 <= exc.code < 400, f'Redirect refused for {name}')
        except (OSError, HTTPException):
            pass
        if attempt < 3:
            sleep(2)
    raise ValueError(f'Unavailable or changed release file at {name}')


def check(base, manifests, refresh=None):
    """Compare original URLs by default. Optionally bypass a stale Pages cache."""
    require(re.fullmatch(r'https://[A-Za-z0-9][A-Za-z0-9.-]*/(?:[A-Za-z0-9._~-]+/)*', base)
            and not {'.', '..'} & set(base.split('/')), 'Use an HTTPS directory ending in /')
    require(refresh is None or re.fullmatch(r'[A-Za-z0-9._-]{1,96}', refresh), 'Invalid refresh ID')
    expected, digests = _manifests(manifests)
    opener = build_opener(_NoRedirect())
    actual = {}

    def retrieve(name):
        fingerprint, raw = _fetch(opener, base, name, expected[name], refresh)
        if name.endswith('/index.html'):
            return name, fingerprint, _Links(raw).links
        if name.endswith('/record.json'):
            record = decode(raw)
            require(type(record) is dict and 'corrects' in record, 'Missing correction reference')
            return name, fingerprint, record['corrects']
        return name, fingerprint, None

    # Keep only fingerprints, link sets and the explicit correction targets.
    links, targets = {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, digest, value in pool.map(retrieve, sorted(expected)):
            actual[name] = digest
            folder, leaf = name.rsplit('/', 1)
            if leaf == 'index.html':
                links[folder] = value
            if leaf == 'record.json':
                targets[folder] = value
    for folder, hrefs in links.items():
        wanted = DOCUMENTS | {'../../index.html'}
        prior = targets[folder]
        if prior is not None:
            require(isinstance(prior, str) and re.fullmatch(DIGEST, prior) and f'versions/{prior}' != folder
                    and f'versions/{prior}/index.html' in actual, f'Missing original for {folder}')
            wanted.add(f'../{prior}/index.html')
        require(hrefs == wanted, f'Unexpected or missing supporting links in {folder}')
    return dict(schema='software-evidence/release-url-check/1', base=base, checked_at=project_identity.now(),
                manifests=digests, files=actual, refresh=refresh)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, help='Public HTTPS directory ending in /')
    parser.add_argument('--manifest', required=True, action='append', type=Path, help='Retained local manifest')
    parser.add_argument('--refresh', help='Optional cache-busting run ID')
    parser.add_argument('--out', type=Path, help='Write a new receipt only on a complete match')
    args = parser.parse_args(argv)
    receipt = check(args.base, args.manifest, args.refresh)
    if args.out:
        with args.out.open('xb') as stream:
            stream.write(encode(receipt))
    print(len(receipt['files']), 'immutable URLs and all supporting links match',
          len(receipt['manifests']), 'retained manifest(s)')


if __name__ == '__main__':
    main()
