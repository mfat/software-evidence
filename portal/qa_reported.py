"""Call sites reported by an AI scanner or a person, for lines no static scanner found.

A static scanner has fixed rules and misses calls it has no rule for. An AI scanner or a person
can point at such a line: a file, a line number, the exact text of the line and one of the fixed
categories. The tool confirms that the line exists in the pinned version and reads as quoted.
It does not confirm that the line is the call it is said to be. A reported call site therefore
keeps the label of whoever reported it and is counted apart from the call sites static scanners
found. It is never merged with them.

The file is untrusted input. Nothing in it configures the run.
"""
from collections import defaultdict
from pathlib import Path
import re

from . import core, inventory_git, projects, qa_protocol as protocol
from .architecture import CATEGORIES
from .core import require

SCHEMA = 'software-evidence/reported-call-sites/1'
NAME = re.compile(r'[a-z][a-z0-9-]{0,30}')
MOST = 500
RULES = 8  # static scanner rules listed per reported call site
CHECKED = ('The tool confirmed that each line exists in this version and reads as quoted. '
           'It did not check that the line is the kind of call it is said to be.')


def _reporter(value):
    require(type(value) is dict and {'name'} <= value.keys() <= {'name', 'kind', 'version'}, 'A reporter has a name')
    require(isinstance(value['name'], str) and NAME.fullmatch(value['name']), 'Reporter names are short and lower case')
    # Whoever reports is treated as an AI scanner unless it declares itself a person.
    kind = value.get('kind', 'model')
    require(kind in ('model', 'human'), 'Reporter kind is model or human')
    row = dict(name=value['name'], kind=kind)
    if 'version' in value:
        row['version'] = protocol.string(value['version'], 100)
    return row


def validate(data):
    """Check the shape of one file. Returns the reporter."""
    protocol.fields(data, 'schema repo commit reporter call_sites')
    require(data['schema'] == SCHEMA, 'Not a file of reported call sites')
    projects._repo(data['repo'])
    inventory_git._oid(data['commit'])
    reporter = _reporter(data['reporter'])
    seen = set()
    for site in protocol.array(data['call_sites'], 1, MOST):
        require(type(site) is dict and {'path', 'line', 'text', 'category'} <= site.keys()
                <= {'path', 'line', 'text', 'category', 'note'}, 'A reported call site has path, line, text and category')
        protocol.path(site['path'])
        require(type(site['line']) is int and 1 <= site['line'] <= 10_000_000, 'Invalid line number')
        require('\n' not in protocol.string(site['text'], 8192, multiline=True), 'Quote exactly one line')
        require(isinstance(site['category'], str) and site['category'] in CATEGORIES,
                'Unknown category. Use one of: ' + ', '.join(CATEGORIES))
        if 'note' in site:
            protocol.string(site['note'], 300)
        key = site['path'], site['line'], site['category']
        require(key not in seen, 'Repeated call site')
        seen.add(key)
    return reporter


def _lines(text):
    # Split on LF only, as the quote check for statements does.
    return text.removesuffix('\n').split('\n')


def bind(inputs, req, files, found, answers):
    """Check every reported line against the pinned files. One record per reporter, in the order given.

    ``files`` maps a path to (blob, text, ...). ``found`` lists (path, line, category, rule) for every
    call site a static scanner found in this run. ``answers`` are the checked answers of the review.
    """
    from .qa_check import TOPICS  # the question a category belongs to, as for the static scanners
    rules = defaultdict(set)
    for path, line, _, rule in found:
        rules[path, line].add(rule)
    cited = {(r['path'], i) for a in answers for c in a['claims'] for r in c['citations']
             for i in range(r['start'], r['end'] + 1)}
    result, names = [], set()
    for data in inputs:
        reporter = validate(data)
        require(data['repo'].casefold() == req['repo'].casefold() and data['commit'] == req['commit'],
                'The reported call sites are for another repository or version. Report them again for this commit.')
        require(reporter['name'] not in names, 'Two files of reported call sites name the same reporter')
        names.add(reporter['name'])
        kept, left = [], []
        for site in data['call_sites']:
            entry = files.get(site['path'])
            if entry is None:
                reason = 'The file is not in this version or is not readable text'
            else:
                lines = _lines(entry[1])
                reason = ('The file has fewer lines' if site['line'] > len(lines) else
                          'The line does not read as quoted' if lines[site['line'] - 1] != site['text'] else None)
            if reason:
                left.append(dict(path=site['path'], line=site['line'], category=site['category'], reason=reason))
                continue
            same = sorted(rules.get((site['path'], site['line']), ()))
            row = dict(path=site['path'], line=site['line'], text=site['text'], category=site['category'],
                       blob=entry[0], question=(TOPICS.get(site['category']) or (None,))[0],
                       static_rules=same[:RULES], static_rules_total=len(same),
                       quoted=(site['path'], site['line']) in cited)
            if 'note' in site:
                row['note'] = site['note']
            kept.append(row)
        result.append(dict(reporter, sha256=core.sha(core.encode(data)), call_sites=kept, left_out=left))
    return result


def rebuild(published, req):
    """Turn the reported call sites a published report shows back into input files, for an audit."""
    try:
        files = []
        for r in published:
            if not r['call_sites']:
                continue
            reporter = {k: r[k] for k in ('name', 'kind', 'version') if k in r}
            sites = [{k: s[k] for k in ('path', 'line', 'text', 'category', 'note') if k in s} for s in r['call_sites']]
            files.append(dict(schema=SCHEMA, repo=req['repo'], commit=req['commit'], reporter=reporter, call_sites=sites))
        return files
    except (KeyError, TypeError, AttributeError):
        raise ValueError('The published list of reported call sites is malformed') from None


def count(n, noun='call site'):
    return f'{n:,} {noun}' + ('' if n == 1 else 's')


def totals(reported):
    """(shown, not found by any static scanner, left out) over every reporter."""
    sites = [s for r in reported or () for s in r['call_sites']]
    return (len(sites), sum(not s['static_rules_total'] for s in sites),
            sum(len(r['left_out']) for r in reported or ()))


def brief(reported):
    """Rows for brief.json. Each names its source, so a program never mistakes one for a static scanner's."""
    return [dict(path=s['path'], line=s['line'], category=s['category'], question=s['question'],
                 source='ai_scanner' if r['kind'] == 'model' else 'person_self_declared', reporter=r['name'],
                 also_found_by_static_scanner=s['static_rules'], quoted_by_a_statement=s['quoted'],
                 **({'note': s['note']} if 'note' in s else {}))
            for r in reported for s in r['call_sites']]


# ---- writing a file ------------------------------------------------------------------------------

def _text_at(git, commit, path, line):
    try:
        raw = inventory_git._git(git, 'cat-file', 'blob', f'{commit}:{path}')
        text = raw.decode('utf-8')
    except (ValueError, UnicodeDecodeError):
        raise ValueError(f'{path} is not a readable text file in commit {commit[:12]}') from None
    lines = _lines(text)
    require(line <= len(lines), f'{path} has {len(lines)} lines')
    return lines[line - 1]


def add(target, repo, git, commit, where, category, name, person=False, note=None, version=None):
    """Add one call site to a file of reported call sites, creating the file when needed.

    The text of the line is copied from the commit, so it always reads as quoted. Entries already in
    the file are checked again at this commit. One that no longer matches is dropped and returned.
    """
    git, target = Path(git).resolve(), Path(target)
    commit = inventory_git._oid(commit)
    inventory_git._commit(git, commit)
    path, _, number = where.rpartition(':')
    require(path and number.isdigit() and int(number) > 0, 'Name the line as PATH:LINE, for example src/net.go:41')
    line = int(number)
    protocol.path(path)
    sites, dropped = [], []
    if target.exists():
        old = protocol.load(target)
        reporter = validate(old)
        require(old['repo'].casefold() == repo.casefold(), 'This file is for another repository')
        require(reporter['name'] == name and reporter['kind'] == ('human' if person else 'model'),
                'This file belongs to another reporter. Use another file, one per reporter.')
        repo = old['repo']
        version = version or reporter.get('version')
        for site in old['call_sites']:
            try:
                same = _text_at(git, commit, site['path'], site['line']) == site['text']
            except ValueError:
                same = False
            (sites if same else dropped).append(site)
    reporter = dict(name=name, kind='human' if person else 'model')
    if version:
        reporter['version'] = version
    site = dict(path=path, line=line, text=_text_at(git, commit, path, line), category=category)
    require(site['text'].strip(), 'That line is empty')
    if note:
        site['note'] = note
    sites = [s for s in sites if (s['path'], s['line'], s['category']) != (path, line, category)] + [site]
    data = dict(schema=SCHEMA, repo=repo, commit=commit, reporter=reporter, call_sites=sites)
    validate(data)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(core.encode(data))
    return data, dropped
