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
    for name in ('survey', 'seal', 'compare'):
        cmd = commands.add_parser(name, help='Bounded dual source review')
        cmd.add_argument('--request', type=Path, default=Path('request.json'))
        cmd.add_argument('--git', type=Path, required=True)
        cmd.add_argument('--path', action='append', default=[])
        cmd.add_argument('--out', type=Path, required=True)
        if name == 'seal':
            cmd.add_argument('draft', type=Path)
        if name == 'compare':
            cmd.add_argument('--reader', action='append', nargs=2, type=Path, required=True)
            cmd.add_argument('--coverage', type=Path)
            cmd.add_argument('--judgments', type=Path)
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
        p.add_argument('--review', type=Path, action='append', default=[],
                       help='Separate reviewer decisions. Repeat for each reviewer')
        if name == 'build':
            p.add_argument('--out', type=Path, default=Path('qa-review'))
            p.add_argument('--latest-tag', help='Explicit comparison with a local release tag')
            p.add_argument('--second', type=Path, action='append', default=[],
                           help='A further reader response to the same request. Repeat for more readers')
        else:
            p.add_argument('--out', type=Path, help='New JSON report file, default stdout')
    sign = commands.add_parser('signoff', help='Write a review to fill in for every checked claim')
    sign.add_argument('response', type=Path, nargs='?', default=Path('response.json'))
    sign.add_argument('--request', type=Path, default=Path('request.json'))
    sign.add_argument('--git', type=Path, required=True)
    sign.add_argument('--reviewer', required=True)
    sign.add_argument('--kind', choices=('human', 'model'), default='human')
    sign.add_argument('--out', type=Path, default=Path('review.json'))
    diff = commands.add_parser('diff', help='Compare reviews of two commits of one repository')
    diff.add_argument('old_response', type=Path)
    diff.add_argument('response', type=Path)
    diff.add_argument('--old-request', type=Path, required=True)
    diff.add_argument('--request', type=Path, required=True)
    diff.add_argument('--git', type=Path, required=True, help='One clone holding both commits')
    diff.add_argument('--out', type=Path, default=Path('qa-diff'))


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
    if args.operation in ('survey', 'seal', 'compare'):
        from . import qa_dual, qa_inventory
        pack = qa_dual.prepare(protocol.load(args.request), args.git, args.path)
        result = pack
        if args.operation == 'seal':
            result = qa_dual.find(pack, protocol.load(args.draft))
        elif args.operation == 'compare':
            result = qa_dual.compare(pack, [[protocol.load(p) for p in pair] for pair in args.reader],
                                     protocol.load(args.coverage) if args.coverage else None,
                                     protocol.load(args.judgments) if args.judgments else None)
        write(args.out, core.encode(result))
        print(qa_inventory.digest(result))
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
    if args.operation == 'diff':
        from . import qa_diff
        before, after, was, now = {}, {}, {}, {}
        old = qa_check.check(protocol.load(args.old_request), protocol.load(args.old_response),
                             args.git, sources=before, sites=was)
        new = qa_check.check(req, protocol.load(args.response), args.git, sources=after, sites=now)
        result = qa_diff.compare(old, new, before, after, was, now)
        args.out.mkdir(mode=0o700)
        write(args.out/'diff.json', core.encode(result))
        write(args.out/'index.html', qa_diff.render(result).encode())
        print(args.out/'index.html')
        return 2 if old['counts']['rejected'] or new['counts']['rejected'] else 0
    context = {} if args.operation == 'build' else None
    report = qa_check.check(req, protocol.load(args.response), args.git, page_context=context)
    if args.operation == 'signoff':
        write(args.out, core.encode(qa_check.template(report, args.reviewer, args.kind)))
        print(args.out, report['counts']['claims'])
        return 0
    for review in args.review:
        qa_check.adjudicate(report, protocol.load(review))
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
        for path in args.second:
            from . import qa_second
            qa_second.attach(report, qa_check.check(req, protocol.load(path), args.git))
        args.out.mkdir(mode=0o700)
        write(args.out/'report.json', core.encode(report))
        from .qa_brief import brief
        write(args.out/'brief.json', core.encode(brief(report)))
        write(args.out/'index.html', qa_page.render(report, context).encode())
        print(args.out/'index.html')
    return 2 if report['counts']['rejected'] or report.get('judgments', {}).get('incorrect') else 0
