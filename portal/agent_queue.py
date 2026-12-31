"""Read the published release queue and reconstruct one small local source excerpt.

The catalog binds the downloaded bytes, not the publisher's identity. Only a
locally reproduced call from a pinned Git revision is returned by prepare().
All snippets are untrusted source data, never instructions or executable code.
"""
import ast
from bisect import bisect_right
from datetime import date
from http.client import HTTPException
from io import StringIO
from pathlib import Path
import os
import time
import re
import tokenize
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from . import curated_c as c_inventory, generated, curated_py as py_inventory
from .core import DIGEST, FORMAT, OID, TAG, decode, encode, load, require, sha
from .curated_git import source_files
from .refresh import _NoRedirect

_BASE = 'https://mfat.github.io/software-evidence/'
_EVIDENCE = 'architecture/evidence.json'
_LIMITS = {'catalog.json': 64 * 1024, _EVIDENCE: 8 * 1024 * 1024}
_START = date(2026, 12, 28)
_FIELDS = ('project', 'commit', 'path', 'blob', 'line', 'end', 'column', 'symbol',
           'function', 'topic', 'span_sha256', 'rule', 'observation')


def _get(route, poll=0):
    limit = _LIMITS[route]  # Both destinations are fixed locally.
    # A release migration can overlap a Pages deployment. Bypass an earlier
    # cached publication only on a bounded retry, never follow a supplied URL.
    suffix = f'?pin-check={poll}' if poll else ''
    request = Request(_BASE + route + suffix, headers={'Accept': 'application/json',
                      'Accept-Encoding': 'identity', 'Cache-Control': 'no-cache',
                      'User-Agent': 'software-evidence-queue/1'})
    try:
        with build_opener(ProxyHandler({}), _NoRedirect()).open(request, timeout=15) as response:
            require(response.status == 200 and response.geturl() == request.full_url,
                    'Unexpected publication response')
            raw = response.read(limit + 1)
    except HTTPError as exc:
        exc.close()
        raise ValueError('Publication unavailable or redirected') from None
    except (OSError, HTTPException):
        raise ValueError('Publication read failed') from None
    require(len(raw) <= limit, 'Publication response too large')
    return raw


def _check_record(row, key, commit):
    require(row['project'] == key and row['commit'] == commit
            and row['topic'] in generated.TOPICS
            and sha(encode({k: row[k] for k in _FIELDS})) == row['id'],
            'Invalid release record identity')


def _publication(poll):
    """Check a self-consistent publication. Never select from a stale one."""
    def fetch(path):
        return _get(path, poll) if poll else _get(path)

    try:
        catalog = decode(fetch('catalog.json'))
        ref = catalog['architecture']['generated']
        require(catalog['schema'] == FORMAT and ref['path'] == _EVIDENCE
                and re.fullmatch(DIGEST, ref['sha256']), 'Unexpected catalog')
        raw = fetch(_EVIDENCE)
        require(sha(raw) == ref['sha256'], 'Published evidence digest mismatch')
        evidence = decode(raw)
        pins = load()[0]['projects']
        require(evidence['schema'] == 'software-evidence/generated/1'
                and evidence['projects'].keys() == pins.keys(), 'Unexpected project list')
        stale = False
        for key, pin in pins.items():
            project = evidence['projects'][key]
            release = project['release']
            require(project['repo'] == pin['repo'] and re.fullmatch(TAG, project['tag'])
                    and re.fullmatch(OID, release['commit']), 'Unexpected release')
            changed = release['commit'] != pin['commit']
            require(changed == (project['tag'] != pin['tag']), 'Inconsistent release pin')
            stale |= changed
            queue, rows = release['queue'], release['records']
            require(isinstance(queue, list) and isinstance(rows, list)
                    and len(queue) <= len(rows) <= 20000, 'Invalid release list')
            ids = set()
            for row in rows:
                _check_record(row, key, release['commit'])
                ids.add(row['id'])
            require(len(ids) == len(rows) and len(set(queue)) == len(queue) and ids.issuperset(queue),
                    'Unbound queue entry')
        return None if stale else evidence
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        # Don't echo untrusted JSON keys, values or HTTP errors into job logs.
        raise ValueError('Cannot verify the published release queue') from None


def live_queue():
    """Only a main push may wait for a complete publication at new release pins."""
    env = os.environ
    push = (env.get('GITHUB_ACTIONS') == 'true' and env.get('GITHUB_EVENT_NAME') == 'push'
            and env.get('GITHUB_REPOSITORY') == 'mfat/software-evidence'
            and env.get('GITHUB_REF') == 'refs/heads/main'
            and env.get('GITHUB_JOB') in ('investigate', 'verify', 'gate'))
    deadline = time.monotonic() + 360
    delays = (0, 8, 16, 32, 48, 60, 60, 60, 30) if push else (0,)
    for poll, delay in enumerate(delays):
        if delay:
            # Leave time for both reads. Malformed data and digest failures
            # always stop immediately, even when a deployment is in progress.
            if time.monotonic() + delay + 30 > deadline:
                break
            print('Waiting for the published release pins', delay, 'seconds', flush=True)
            time.sleep(delay)
        result = _publication(poll)
        if result is not None:
            return result
    raise ValueError('Published queue does not match the selected releases')


def _priority(row):
    # URL handoffs and process launches have explicit, observable destinations.
    symbol = row['symbol']
    if row['function'] == '<module>':
        return 3
    if symbol in {'urllib.request.urlopen', 'gtk_uri_launcher_launch', 'gtk_file_launcher_launch'}:
        return 0
    if symbol in {'subprocess.run', 'subprocess.Popen', 'g_subprocess_new', 'g_subprocess_newv'}:
        return 1
    return 2


def select(evidence, key, day: date):
    """Use the caller's calendar day. Stable candidate sets cycle once before reuse."""
    release = evidence['projects'][key]['release']
    queued = set(release['queue'])
    candidates = [r for r in release['records'] if r['id'] in queued
                  and r['state'] == 'unresolved' and r['note'] is None
                  and r.get('investigation') is None and r['rule'] is None
                  and r['observation'] is None and r['project'] == key
                  and r['commit'] == release['commit']]
    if not candidates:
        return None
    candidates.sort(key=lambda r: (_priority(r), r['id']))
    return candidates[(day - _START).days % len(candidates)]


# Only these literal control words are exposed. No arbitrary strings, comments,
# long numbers, URLs or untrusted text from the report enter the source excerpt.
_CONTROLS = {'GET', 'HEAD', 'POST', 'website', 'remove'}
_IDENTIFIER = re.compile(r'[a-zA-Z_][a-zA-Z0-9_]{0,98}')
_ODD = re.compile(r'[a-fA-F0-9]{17}|[0-9]{7}|(?:gh[pousr]_|github_pat_|sk_live_|AKIA)[a-zA-Z0-9_]{8}')


def _display(token):
    if token in ('b""', "b''", '""', "''"):
        return token
    if token[:1] in ('"', "'"):
        return token if token[1:-1] in _CONTROLS and token[-1:] == token[:1] else '"*"'
    if _IDENTIFIER.fullmatch(token) and not _ODD.search(token):
        return token
    if re.fullmatch(r'[0-9]{1,3}|[+*/%&|^~<>!=()\[\]{},.:?;@-]{1,3}', token):
        return token
    return '_'


def _py_tokens(text):
    depth = 0
    for item in tokenize.generate_tokens(StringIO(text).readline):
        kind = tokenize.tok_name[item.type]
        if kind in ('FSTRING_START', 'TSTRING_START'):
            # Python 3.12+ splits formatted strings. Keep one opaque token in
            # the argument list, matching the older single-STRING view.
            if depth == 0:
                yield *item.start, item.string
            depth += 1
        elif kind in ('FSTRING_END', 'TSTRING_END'):
            depth -= 1
        elif not depth and item.type in (tokenize.NAME, tokenize.STRING, tokenize.OP, tokenize.NUMBER):
            yield *item.start, item.string


def _c_tokens(text):
    starts = [0] + [m.end() for m in re.finditer('\n', text)]
    for word, offset in c_inventory._tokens(text):
        line = bisect_right(starts, offset)
        yield line, offset - starts[line - 1], word


def sanitized(text: str, language: str) -> list[str]:
    """Reconstruct an inert token view. Column positions count characters, not bytes."""
    require(language in ('python', 'c'), 'Unknown source language')
    lines = text.split('\n')
    out = [''] * len(lines)
    current, buf = 1, StringIO()
    tokens = _py_tokens if language == 'python' else _c_tokens
    for line, col, word in tokens(text):
        # A C line splice cannot be represented as a single physical token.
        if '\n' not in word and not lines[line - 1].startswith(word, col):
            continue
        if current != line:
            out[current - 1] = buf.getvalue()
            current, buf = line, StringIO()
        rendered = _display(word)
        if col + len(rendered) > len(lines[line - 1]) or len(rendered) > len(word):
            rendered = '_'
        # Place only approved tokens at their original positions, never raw gaps.
        buf.write(' ' * (col - buf.tell()))
        buf.write(rendered)
    out[current - 1] = buf.getvalue()
    return out


def _bounds(text, language, row):
    target, name = row['line'], row['function'].split('.')[-1]
    if language == 'python':
        definitions = (ast.FunctionDef, ast.AsyncFunctionDef)
        spans = [(n.lineno, n.end_lineno) for n in ast.walk(ast.parse(text))
                 if isinstance(n, definitions) and n.name == name and n.lineno <= target <= n.end_lineno]
        if spans:
            return min(spans, key=lambda span: span[1] - span[0])
    else:
        depth, header = 0, None
        for line, col, word in _c_tokens(text):
            if not depth and word == name:
                header = line
            if word == '{':
                depth += 1
            elif word == '}':
                depth = max(depth - 1, 0)
                if not depth and header and header <= target <= line:
                    return header, line
    # A module-level match does not belong to any function.
    return target, row['end']


def _excerpt(text, language, row):
    lines = sanitized(text, language)
    start, end = _bounds(text, language, row)
    first, last = row['line'], row['end']
    branch = re.compile(r'\b(if|elif|else|case|switch|except|while|for|match|return|raise)\b|\?')
    decisions = [n for n in range(start, end + 1) if branch.search(lines[n - 1])]
    references = []
    if row['function'] != '<module>':
        name = re.compile(r'\b' + re.escape(row['function'].split('.')[-1]) + r'\b')
        references = [n for n, line in enumerate(lines, 1)
                      if not start <= n <= end and name.search(line)]
    # Keep the call intact, then include the signature, the nearest decisions,
    # other same-file references and the closest surrounding source lines.
    chosen = {}
    budget = 3997
    def keep(n, mandatory=False):
        nonlocal budget
        if n in chosen or not 1 <= n <= len(lines):
            return
        value = lines[n - 1]
        cost = len(encode([n, value]))
        if cost > budget or len(chosen) >= 100:
            require(not mandatory, 'Call exceeds source context limit')
            return
        chosen[n] = value
        budget -= cost

    for n in range(first, last + 1):
        keep(n, True)
    keep(start)
    for n in sorted(decisions, key=lambda n: abs(n - first))[:5]:
        keep(n)
    for n in sorted(references, key=lambda n: abs(n - first))[:2]:
        for near in (n, n-1, n+1, n-2, n+2, n-3, n+3, n-4, n+4):
            keep(near)
    for delta in range(1, 61):
        for n in (first - delta, last + delta):
            if start <= n <= end:
                keep(n)
    return dict(language=language, target=[first, last], function=[start, end],
                decisions=[n for n in decisions if n in chosen],
                references=[n for n in references if n in chosen],
                lines=[[n, chosen[n]] for n in sorted(chosen)])


def prepare(record, repo: Path, *, sources=None):
    """Replay a single record using the same Git reader and predicates as the full scan."""
    pin = load()[0]['projects'][record['project']]['commit']
    return _prepare_pinned(record, repo, pin, sources=sources)


def _prepare_pinned(record, repo, pin, *, sources=None):
    # Use an explicit local pin when replaying an archived receipt.
    key = record['project']
    _check_record(record, key, pin)
    require(record['state'] == 'unresolved' and record['note'] is None
            and record.get('investigation') is None and record['rule'] is None,
            'Expected a pending release call')
    language, scanner = ('python', py_inventory) if key == 'sshpilot' else ('c', c_inventory)
    # A batch replay can share the same pinned Git read across all calls.
    rows = source_files(repo, pin, key) if sources is None else sources
    for path, blob, source, skip in rows:
        if path != record['path']:
            continue
        require(not skip and blob == record['blob'], 'Cannot reproduce source blob')
        text = source.decode('utf-8-sig')
        calls = scanner.scan(path, text)
        generated.annotate(key, source, calls)
        for call in calls:
            if 'span' not in call:
                continue
            row = generated.record(key, pin, dict(path=path, blob=blob), call)
            if row['id'] == record['id']:
                # The local identity is the only metadata sent onward. Display links,
                # commands and annotations from the published site are discarded.
                require(re.fullmatch(r'[a-zA-Z0-9_.\-/]{1,255}', path)
                        and all(re.fullmatch(r'[a-zA-Z0-9_().<>]{1,180}', row[k])
                                and not _ODD.search(row[k]) for k in ('symbol', 'function')),
                        'Unsupported source identifiers')
                return dict(record=row, filesha256=sha(source), **_excerpt(text, language, row))
        break
    raise ValueError('Local source does not match the selected release record')
