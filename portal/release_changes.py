"""Publish a release comparison alongside an archive without rewriting an observation."""
from pathlib import Path
import sys

from . import change_page, issue_trace, projects, release_pair
from .core import decode, encode, read, require, sha

SCHEMA = 'software-evidence/release-comparison/1'


def compare(archive, before, after, record=None):
    pair = release_pair.compare(archive, before, after)
    trace = None
    if record is not None:
        trace = issue_trace.describe(record)
        require(trace['repo'] == pair['project']['repo'], 'Issue belongs to a different project')
    return dict(schema=SCHEMA, pair=pair, trace=trace,
                trace_sha256=sha(encode(record)) if trace else None)


def include(archive, files, catalog):
    config = Path(archive) / 'comparison.json'
    require(not config.is_symlink(), 'Invalid release selection')
    if not config.exists():
        return
    selection = read(config)
    require(set(selection) == {'before', 'after', 'trace_sha256'}, 'Invalid comparison selection')
    record = None
    if selection['trace_sha256'] is not None:
        path = config.with_name('trace.json')
        require(not path.is_symlink() and path.is_file(), 'Missing issue trace')
        raw = path.read_bytes()
        record = decode(raw)
        require(raw == encode(record) and sha(raw) == selection['trace_sha256'] and record is not None,
                'Issue trace differs from the retained selection')
        files['trace.json'] = raw
    report = compare(archive, selection['before'], selection['after'], record)
    files['compare.json'] = encode(report)
    files['compare.html'] = change_page.render(report)
    catalog['comparison'] = dict(path='compare.json', sha256=sha(files['compare.json']),
                                 page='compare.html', page_sha256=sha(files['compare.html']))


def parser(commands):
    pair = commands.add_parser('compare', help='Compare two observations for a question as JSON')
    pair.add_argument('--archive', type=Path, required=True)
    pair.add_argument('--before', required=True)
    pair.add_argument('--after', required=True)
    pair.add_argument('--trace', type=Path, help='Include a frozen source history for this repository')
    trace = commands.add_parser('trace', help='Capture a public issue and release history from GitHub and Git')
    trace.add_argument('--spec', type=Path, required=True)
    trace.add_argument('--git', type=Path, required=True)
    trace.add_argument('--out', type=Path, required=True)
    verify = commands.add_parser('verify-trace', help='Repeat a source check without running the application')
    verify.add_argument('--record', type=Path, required=True)
    source = verify.add_mutually_exclusive_group(required=True)
    source.add_argument('--git', type=Path, help='Local full repository with all the cited release tags')
    source.add_argument('--fetch', action='store_true', help='Read public GitHub metadata and fetch fresh tags')
    verify.add_argument('--public', action='store_true', help='Also check GitHub metadata with a local clone')
    verify.add_argument('--expected', help='Independent SHA-256 of the saved trace')


def main(args):
    if args.operation == 'compare':
        report = compare(args.archive, args.before, args.after, read(args.trace) if args.trace else None)
        sys.stdout.buffer.write(encode(report))
        return 0
    if args.operation == 'trace':
        record = issue_trace.capture(read(args.spec), args.git, projects._github)
        raw = encode(record)
        with args.out.open('xb') as stream:
            stream.write(raw)
        print(sha(raw), args.out)
        return 0
    raw = args.record.read_bytes()
    require(args.expected is None or args.expected == sha(raw), 'Independent trace digest mismatch')
    record = decode(raw)
    require(encode(record) == raw, 'Expected canonical trace bytes')
    if args.fetch:
        trace = issue_trace.fetch_and_verify(record)
    else:
        trace = issue_trace.verify(record, args.git, projects._github if args.public else None)
    rows = trace['releases']
    scope = 'GitHub and Git' if args.fetch or args.public else 'Git against saved metadata'
    print(scope, 'match', sha(raw))
    print(trace['repo'], 'issue', trace['issue']['number'], 'commit', trace['fix']['commit'])
    print(len(rows), 'stable releases checked through', rows[-1]['tag'], rows[-1]['commit'])
    print('Regression test', 'present, not run' if trace['regression'] else 'not cited')
    print(len(trace['review']), 'changed files for review. Observed', trace['observed_at'])
    return 0
