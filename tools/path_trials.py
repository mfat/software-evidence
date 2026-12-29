"""Compare two fresh Python path scans with the answers committed before the tracer."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from portal import inventory_git, path_report
from portal.core import BASE, decode, encode, require, sha

REPO = 'mfat/software-evidence'
COMMIT = '94f8b151cf61fbe8ef7050c7c0d786c25289e2e4'
ROOT = 'fixtures/python-paths/v1'
FROZEN = '6f3cf3d31faa0d43e19f164d9adbd574bfcc983688fbe78ef7515a202eb52c65'
ORDERS = ('forward', 'reverse')


def _read(directory, path):
    files = {}
    for name, _, raw, error in inventory_git.selected_files(directory, COMMIT, (path,), lambda _: True):
        require(not error and name.startswith(ROOT + '/'), 'Incomplete path fixtures')
        files[name[len(ROOT) + 1:]] = raw
    return files


def scan(directory, order):
    """Each worker reads the questions and the isolated Python roots. No key here."""
    raw = _read(directory, ROOT + '/queries.json')
    queries = decode(raw['queries.json'])['cases']
    require(set(queries) == {f'{i:02}' for i in range(1, 13)}, 'Unexpected fixture IDs')
    return {i: path_report.report(directory, REPO, COMMIT, ROOT + '/' + i, queries[i])
            for i in sorted(queries, reverse=(order == 'reverse'))}


def _worker(directory, order):
    return subprocess.run(
        [sys.executable, '-B', '-E', '-S', '-m', 'tools.path_trials',
         '--git', str(directory.resolve()), '--scan', order],
        cwd=BASE, check=True, timeout=120, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
    ).stdout


def _check_case(case, row, query, expected, hashes):
    root = ROOT + '/' + case
    require((row['repo'], row['commit'], row['root']) == (REPO, COMMIT, root),
            'Wrong Git revision or root for ' + case)
    require(row['schema'] == 'software-evidence/python-path/1' and row['limits'] == path_report.LIMITS,
            'Missing path format or scope limits for ' + case)
    files = {k[len(case) + 1:]: v for k, v in hashes.items() if k.startswith(case + '/')}
    require(row['files'] == files, 'Wrong source files for ' + case)
    require(encode(row['query']) == encode(query), 'Wrong question for ' + case)
    require(encode(row['answer']) == encode(expected), 'Unexpected path answer for ' + case)

    # Use the frozen locations, independently of the tracer's link generation.
    def link(point):
        return f'https://github.com/{REPO}/blob/{COMMIT}/{root}/{point[0]}#L{point[1]}'

    require(row['links'] == dict(
        source=link(query['source']), use=link(query['use']),
        imports=[link(p) for p in expected['imports']],
        path=[link(step[1:]) for step in expected['path']],
        boundary=link(expected['boundary']) if expected['boundary'] else None,
    ), 'Unpinned or misplaced citation for ' + case)


def exercise(directory):
    forward, reverse = (_worker(directory, order) for order in ORDERS)
    require(forward == reverse, 'Clean scans disagree')
    rows = decode(forward)
    require(encode(rows) == forward, 'Noncanonical scan')
    files = _read(directory, ROOT)
    hashes = {name: sha(raw) for name, raw in files.items()}
    require(sha(encode(hashes)) == FROZEN, 'The frozen fixture contents differ')
    queries = decode(files['queries.json'])['cases']
    key = decode(files['expected.json'])['cases']
    require(rows.keys() == queries.keys() == key.keys(), 'Missing or unexpected cases')
    require(len({r['tracer_sha256'] for r in rows.values()}) == 1, 'Different tracers within a scan')
    for case, row in rows.items():
        _check_case(case, row, queries[case], key[case], hashes)
    counts = Counter(row['answer']['result'] for row in rows.values())
    return dict(schema='software-evidence/python-path-trials/1', repo=REPO, commit=COMMIT,
                root=ROOT, fixture_sha256=FROZEN, expected_sha256=hashes['expected.json'],
                scan_sha256=dict(forward=sha(forward), reverse=sha(reverse)), counts=dict(counts), cases=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--git', type=Path, default=BASE, help='Local clone with fixture commit ' + COMMIT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--out', type=Path, help='Write evidence to a new JSON file')
    mode.add_argument('--check', type=Path, help='Require exact agreement with an earlier report')
    mode.add_argument('--scan', choices=ORDERS, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.scan:
        sys.stdout.buffer.write(encode(scan(args.git, args.scan)))
        return
    result = exercise(args.git)
    raw = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    if args.out:
        with args.out.open('xb') as output:
            output.write(raw)
    if args.check:
        require(args.check.read_bytes() == raw, 'Saved path evidence differs from this run')
    print(json.dumps(dict(counts=result['counts'], scan_sha256=result['scan_sha256'], report_sha256=sha(raw))))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit('Path trials stopped. ' + str(exc))
