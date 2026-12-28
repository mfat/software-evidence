"""Exchange review-only JSON with an agent of your choice. Never launch an agent."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import stat
import sys

from . import agent_claims, agent_protocol, agent_queue, agent_tests
from .agent import ERRORS, KEYS
from .core import DIGEST, decode, encode, require, sha

REQUEST_LIMIT = 128 * 1024
REPORT_LIMIT = 64 * 1024


def _read(path, limit=REPORT_LIMIT):
    """Treat all input files as untrusted, including packets exported previously."""
    require(not path.is_symlink() and path.is_file(), 'Expected a regular file')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as handle:
        info = os.fstat(handle.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, 'Invalid file size')
        raw = handle.read(limit + 1)
        require(len(raw) == info.st_size, 'Unexpected file size')
    data = decode(raw)
    require(isinstance(data, dict), 'Expected a JSON object')
    return data


def _save(path, item, limit=REPORT_LIMIT):
    raw = encode(item)
    require(len(raw) <= limit, 'Output too large')
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as handle:
        handle.write(raw)
    return sha(raw)


def _select(project, ident):
    if ident is not None:
        require(re.fullmatch(DIGEST, ident), 'Invalid record ID')
    evidence = agent_queue.live_queue()
    if ident is not None:
        # Narrow the public queue before applying the same eligibility checks as
        # the daily agent. An ID alone cannot reintroduce a removed operation.
        release = evidence['projects'][project]['release']
        require(ident in release['queue'], 'Not in the public queue')
        evidence = {'projects': {project: {'release': dict(release, queue=[ident])}}}
    candidate = agent_queue.select(evidence, project, datetime.now(timezone.utc).date())
    require(candidate is not None and candidate['project'] == project, 'No eligible release call')
    return candidate


def _restore(project, item, repo):
    record = item['record']
    require(record['project'] == project, 'Wrong source project')
    return agent_queue.prepare(dict(record, state='unresolved', note=None), repo)


def export_request(project, repo, role='author', ident=None, proposal=None, *, measured=False):
    """Only author export reads the live queue. A verifier starts from a saved proposal."""
    if role == 'author':
        require(proposal is None, 'Author requests take no proposal')
        original = None
        context = agent_queue.prepare(_select(project, ident), repo)
    else:
        require(role == 'verifier' and proposal is not None and ident is None,
                'A verifier needs one saved proposal')
        original = _read(proposal)
        context = _restore(project, original, repo)
    if measured:
        require(role=='author', 'Only author exports can pre-run tests')
        result = agent_claims.measure(context,repo,agent_tests.options(context))
        return agent_protocol.measured_request(context,result)
    return agent_protocol.request(context, proposal=original, repo=repo)


def _open_request(project, repo, path):
    packet = _read(path, REQUEST_LIMIT)
    require(packet['project'] == project and packet['role'] in ('author', 'verifier'),
            'Wrong project or role')
    context = _restore(project, packet, repo)
    return context, packet


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='action', required=True)
    export = commands.add_parser('export', allow_abbrev=False, help='Create a request for your agent')
    ingest = commands.add_parser('import', allow_abbrev=False, help='Check a response against local Git')
    replay = commands.add_parser('replay', allow_abbrev=False, help='Rebuild a saved report offline')
    for cmd in (export, ingest, replay):
        cmd.add_argument('--project', choices=KEYS, required=True)
        cmd.add_argument('--git', type=Path, required=True, help='Local clone of the application')
    for cmd in (export, ingest):
        cmd.add_argument('--out', type=Path, required=True, help='New JSON file, never overwritten')
    for cmd in (ingest, replay):
        cmd.add_argument('--request', type=Path, required=True, help='Original request JSON')
    export.add_argument('--role', choices=('author', 'verifier'), default='author')
    export.add_argument('--measured',action='store_true',help='Run the approved tests before author export')
    export.add_argument('--id', help='Full eligible release record ID for an author request')
    export.add_argument('--proposal', type=Path, help='Existing author proposal for verifier requests')
    ingest.add_argument('--response', type=Path, required=True, help='Response from your agent')
    replay.add_argument('--proposal', type=Path, required=True, help='Local author or verifier report')
    args = parser.parse_args(argv)
    if args.action == 'export':
        if args.role == 'verifier' and (args.proposal is None or args.id is not None):
            parser.error('Verifier export requires --proposal and does not accept --id')
        if args.role == 'author' and args.proposal is not None:
            parser.error('Use --role verifier to export a proposal for review')
    try:
        if args.action != 'replay':
            require(not args.out.exists() and not args.out.is_symlink(), 'Choose a new output file')
        if args.action == 'export':
            packet = export_request(args.project, args.git, args.role, args.id, args.proposal,measured=args.measured)
            digest = _save(args.out, packet, REQUEST_LIMIT)
            print(args.project, args.role, 'request_sha256', digest)
        else:
            context, packet = _open_request(args.project, args.git, args.request)
            if args.action == 'import':
                response = _read(args.response)
                report = agent_protocol.consume(context, packet, response, args.git)
                digest = _save(args.out, report)
                print(args.project, packet['role'], 'pending review, report_sha256', digest)
            else:
                report = agent_protocol.replay(context, packet, _read(args.proposal), args.git)
                print(args.project, packet['role'], 'offline replay matched, report_sha256', sha(encode(report)))
            print('The draft and any review remain unapproved. No records were published.')
        return 0
    except ERRORS + (IndexError, OverflowError, SyntaxError):
        # Never echo paths, draft fields, remote content or arbitrary exception details.
        print('Could not verify the exchange. Check the project, release clone, eligible record, '
              'request digest, JSON format and output path.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
