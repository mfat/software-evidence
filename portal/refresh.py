"""Public GitHub reads. Anonymous unless an Actions step opts into a job token."""

import base64
import hashlib
from datetime import datetime, timezone
from http.client import HTTPException
import json
import os
import re
from time import sleep
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

_OID = r'[0-9a-f]{40}'
_REPO = r'[A-Za-z0-9_-]+/(?!\.{1,2}$)[A-Za-z0-9._-]+'
_ADVISORIES = 'security-advisories?state=published&per_page=100&page='
# Restrict both the host and endpoint, including when called outside refresh().
_ALLOWED = re.compile(
    rf'(?:git/ref/tags/|branches/)[A-Za-z0-9._%+-]+|git/tags/{_OID}|'
    rf'git/blobs/{_OID}|git/trees/{_OID}\?recursive=1|issues/[1-9][0-9]*|releases/latest|releases\?per_page=100&page=(?:[1-9]|10)|'
    rf'{re.escape(_ADVISORIES)}[1-3]'
)
_ERRORS = (OSError, HTTPException, KeyError, TypeError, ValueError, RecursionError)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class NoRelease(ValueError):
    """GitHub returned 404 specifically for releases/latest."""


class _TransientError(ValueError):
    """Retryable read failure, carrying only the route and status code."""


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _oid(value):
    _require(isinstance(value, str) and re.fullmatch(_OID, value), 'Invalid GitHub object ID')
    return value


def _ref(name):
    _require(isinstance(name, str) and re.fullmatch(r'[a-zA-Z0-9_.+/-]{1,255}', name)
             and '..' not in name and all(s and s != '.' for s in name.split('/')),
             'Unsupported tag or branch name')
    return quote(name, safe='')


def github(repo, endpoint):
    """Fetch a single allowed route. Never inherit proxy or CLI credentials."""
    _require(re.fullmatch(_REPO, repo) and (endpoint == '' or _ALLOWED.fullmatch(endpoint)),
             'Unsupported GitHub route')
    if endpoint.startswith(('branches/', 'git/ref/tags/')):
        _ref(endpoint.rsplit('/', 1)[-1].replace('%2F', '/').replace('%2B', '+'))
    url = f'https://api.github.com/repos/{repo}' + (f'/{endpoint}' if endpoint else '')
    request = Request(url, headers={'Accept': 'application/vnd.github+json',
                                    'User-Agent': 'software-evidence-reader/1'})
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        token = os.environ.get('PORTAL_GITHUB_TOKEN')
        if token:
            _require(re.fullmatch(r'[A-Za-z0-9._~+/-]+=*', token), 'Invalid Actions token format')
            request.add_unredirected_header('Authorization', 'Bearer ' + token)
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    limit = 8 * 1024 * 1024
    try:
        with opener.open(request, timeout=15) as response:
            body = response.read(limit + 1)
    except HTTPError as exc:
        exc.close()
        if exc.code == 404 and endpoint == "releases/latest":
            raise NoRelease("No published GitHub release") from None
        failure = _TransientError if exc.code in (500, 502, 503, 504) else ValueError
        # Ignore response bodies, redirect targets, server messages and headers.
        raise failure(f'GitHub HTTP {exc.code} for {repo}/{endpoint}') from None
    _require(len(body) <= limit, 'GitHub response too large')
    return json.loads(body.decode('utf-8'))


def _tag_commit(get, repo, name):
    obj = get(repo, 'git/ref/tags/' + _ref(name))['object']
    for _ in range(6):
        sha = _oid(obj['sha'])
        if obj['type'] == 'commit':
            return sha
        _require(obj['type'] == 'tag', 'Unexpected release tag target')
        obj = get(repo, 'git/tags/' + sha)['object']
    raise ValueError('Too many nested release tags')


def _tree(get, repo, commit, paths):
    response = get(repo, f'git/trees/{_oid(commit)}?recursive=1')
    _require(response['truncated'] is False and isinstance(response['tree'], list),
             'Incomplete Git tree')
    result = dict.fromkeys(sorted(paths))
    for item in response['tree']:
        path = item['path']
        if path in result and item['type'] == 'blob' and item['mode'] in ('100644', '100755'):
            _require(result[path] is None, 'Duplicate Git tree path')
            result[path] = _oid(item['sha'])
    return result


def _advisories(get, repo):
    """Only public IDs. Never claim an empty list on a partial or failed response."""
    ids = set()
    try:
        for page in range(1, 4):
            rows = get(repo, _ADVISORIES + str(page))
            if not isinstance(rows, list) or len(rows) > 100:
                return None
            for row in rows:
                if row['state'] != 'published':
                    continue
                if not row['published_at'] or not re.fullmatch(
                        r'GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}', row['ghsa_id']):
                    return None
                ids.add(row['ghsa_id'])
            if len(rows) < 100:
                return sorted(ids)
    except _ERRORS:
        return None
    return None


def check_excerpts(get, repo, sources):
    """Read each text blob once. Recompute its Git ID and compare literal bytes."""
    cache = {}
    for ref in sources:
        oid = _oid(ref['blob'])
        if oid not in cache:
            blob = get(repo, f'git/blobs/{oid}')
            _require(blob['sha'] == oid and blob['encoding'] == 'base64', 'Invalid blob response')
            raw = base64.b64decode(''.join(blob['content'].split()), validate=True)
            header = f'blob {len(raw)}\0'.encode('ascii')
            _require(blob['size'] == len(raw) and b'\0' not in raw and
                     hashlib.sha1(header+raw, usedforsecurity=False).hexdigest() == oid,
                     'Blob identity or size mismatch')
            cache[oid] = raw
        raw = cache[oid]
        first, last = ref['lines']
        count = raw.count(b'\n') + int(bool(raw) and not raw.endswith(b'\n'))
        _require(type(first) is int and type(last) is int and 1 <= first <= last <= count,
                 'Source line range outside blob')
        _require(b'\n'.join(raw.split(b'\n')[first-1:last]) == ref['excerpt'].encode('utf-8'),
                 f'Excerpt mismatch in {ref["path"]} at lines {first}-{last}')


def _project(get, repo, pin, rows, check_bytes):
    tag, commit = pin['tag'], _oid(pin['commit'])
    meta = get(repo, '')
    _require(meta['private'] is False and isinstance(meta['full_name'], str)
             and meta['full_name'].casefold() == repo.casefold(),
             'Expected the configured public GitHub repository')
    branch = meta['default_branch']
    _require(_tag_commit(get, repo, tag) == commit, 'Pinned release tag moved')
    latest = get(repo, 'releases/latest')['tag_name']
    latest_sha = commit if latest == tag else _tag_commit(get, repo, latest)
    head = _oid(get(repo, 'branches/' + _ref(branch))['commit']['sha'])
    sources = [s for row in rows for s in row['sources']]
    paths = {s['path'] for s in sources}
    frozen = _tree(get, repo, commit, paths)
    for source in sources:
        _require(frozen[source['path']] == _oid(source['blob']), 'Pinned release blob mismatch')
    if check_bytes:
        check_excerpts(get, repo, sources)
    current = frozen.copy() if head == commit else _tree(get, repo, head, paths)

    issues = {}
    for row in rows:
        for event in row['history']:
            if event['kind'] != 'issue':
                continue
            number = event['id']
            _require(type(number) is int and number > 0, 'Bad issue number')
            key = str(number)
            if key not in issues:
                state = get(repo, 'issues/' + key)['state']
                _require(state in ('open', 'closed'), 'Invalid GitHub issue state')
                issues[key] = state

    public = _advisories(get, repo)
    return dict(checked_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                latest_tag=latest, latest_sha=latest_sha, default_branch=branch,
                main_sha=head, release_files=frozen, main_files=current,
                issues=issues, advisories=public)


def refresh(data: dict, get=github, *, check_bytes=False) -> dict:
    """Return a new snapshot. A core failure raises ValueError, so keep the last one."""
    remaining = 48

    def fetch(repo, endpoint):
        nonlocal remaining
        for attempt in range(3):
            _require(remaining > 0, 'Refresh request budget exhausted')
            remaining -= 1
            try:
                return get(repo, endpoint)
            except _TransientError:
                if attempt == 2 or not remaining:
                    raise
                sleep(2 ** attempt)

    result = {}
    for key, pin in data['projects'].items():
        repo = pin['repo']
        _require(isinstance(repo, str) and re.fullmatch(_REPO, repo), 'Bad repository name')
        rows = [row for row in data['entries'] if row['project'] == key]
        try:
            result[key] = _project(fetch, repo, pin, rows, check_bytes)
        except ValueError as exc:
            # Avoid echoing API bodies in diagnostics.
            if isinstance(exc, (json.JSONDecodeError, UnicodeError)):
                raise ValueError(f'Invalid GitHub response for {repo}') from None
            raise
        except _ERRORS:
            raise ValueError(f'GitHub metadata unavailable or incomplete for {repo}') from None
    return result
