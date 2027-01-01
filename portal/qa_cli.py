"""Explicit export, offline replay and static rendering. No model is invoked."""
from pathlib import Path

from . import core, projects, inventory_git, qa_protocol as protocol


def parser(actions):
    commands = actions.add_parser('qa', help='Review pinned source claims').add_subparsers(
        dest='operation', required=True)
    export = commands.add_parser('export', help='Pin a trusted request')
    export.add_argument('repo', metavar='OWNER/REPO')
    export.add_argument('--git', type=Path, help='Offline clone, requires --tag or --commit')
    ref = export.add_mutually_exclusive_group()
    ref.add_argument('--tag')
    ref.add_argument('--commit', help='Full commit ID for local repositories without a release')
    export.add_argument('--behavior', action='store_true')
    export.add_argument('--questions', type=Path, help='Additional version 1 questions')
    export.add_argument('--out', type=Path, default=Path('request.json'))
    assign = commands.add_parser('assign', help='Create complete assignments for a pinned request')
    assign.add_argument('--request', type=Path, default=Path('request.json'))
    assign.add_argument('--git', type=Path, required=True)
    assign.add_argument('--out', type=Path, default=Path('assignments'))
    compare = commands.add_parser('reconcile', help='Replay the assignment and compare reader work')
    compare.add_argument('--request', type=Path, default=Path('request.json'))
    compare.add_argument('--git', type=Path, required=True)
    compare.add_argument('--reader', action='append', nargs=3, metavar=('NAME','DISCOVERY','WORK'), required=True)
    compare.add_argument('--out', type=Path, default=Path('investigation'))
    for name in ('check', 'build'):
        p = commands.add_parser(name, help='Replay original inputs against local objects')
        p.add_argument('response', type=Path, nargs='?', default=Path('response.json'))
        p.add_argument('--request', type=Path, default=Path('request.json'))
        p.add_argument('--git', type=Path, required=True)
        p.add_argument('--review', type=Path, help='Optional separate reviewer decisions')
        if name == 'build':
            p.add_argument('--out', type=Path, default=Path('qa-review'))
            p.add_argument('--latest-tag', help='Explicit comparison with a local release tag')
        else:
            p.add_argument('--out', type=Path, help='New JSON report file, default stdout')


def write(path, raw):
    with path.open('xb') as f:
        f.write(raw)


def export(args):
    if args.commit:
        core.require(args.git is not None, 'Supply --git with --commit')
        inventory_git._commit(args.git.resolve(), args.commit)
        tag, commit = None, args.commit
    else:
        pin = projects.register(args.repo, tag=args.tag, local=args.git, ident='review', name='Review')
        tag, commit = pin['tag'], pin['commit']
    custom = protocol.load(args.questions) if args.questions else None
    req = protocol.request(args.repo, tag, commit, args.behavior, custom)
    write(args.out, core.encode(req))
    print(req['commit'], req['request_sha256'])


def main(args):
    if args.operation == 'export':
        export(args)
        return 0
    if args.operation in ('assign', 'reconcile'):
        from . import qa_inventory as inv, qa_readers, qa_desk
        plan, files = inv.assign(protocol.load(args.request), args.git)
        if args.operation == 'assign':
            args.out.mkdir(mode=0o700)
            write(args.out/'brief.txt', (inv.brief_text(plan['brief'])+'\n').encode())
            write(args.out/'assignment.json', core.encode(plan))
            write(args.out/'groups.txt', inv.worksheet(plan, files).encode())
            print(plan['assignment_sha256'])
            return 0
        readers = [qa_readers.read(plan, files, *row) for row in args.reader]
        report = qa_readers.reconcile(plan, readers)
        args.out.mkdir(mode=0o700)
        write(args.out/'report.json', core.encode(report))
        write(args.out/'index.html', qa_desk.render(report).encode())
        print(args.out/'index.html')
        return 0
    from . import qa_check
    req = protocol.load(args.request)
    context = {} if args.operation == 'build' else None
    report = qa_check.check(req, protocol.load(args.response), args.git, page_context=context)
    if args.review:
        qa_check.adjudicate(report, protocol.load(args.review))
    if args.operation == 'check':
        if args.out:
            write(args.out, core.encode(report))
        else:
            print(core.encode(report).decode(), end='')
    else:
        from . import qa_page
        if args.latest_tag:
            report['comparison'] = dict(tag=args.latest_tag,
                                        commit=projects.local_tag(args.git, args.latest_tag))
        args.out.mkdir(mode=0o700)
        write(args.out/'report.json', core.encode(report))
        write(args.out/'index.html', qa_page.render(report, context).encode())
        print(args.out/'index.html')
    return 2 if report['counts']['rejected'] or report.get('judgments', {}).get('incorrect') else 0
