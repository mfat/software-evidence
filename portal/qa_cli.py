"""Explicit export, offline replay and static rendering. A model is started only by `qa scan --launch`."""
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
    audit = commands.add_parser('audit', help='Check a published review against your own run')
    audit.add_argument('review', type=Path, help='The published report.json, or the folder that holds it')
    audit.add_argument('--git', type=Path, required=True, help='Your own clone of the project')
    audit.add_argument('--response', type=Path, help='The original reply, to find statements that were left out')
    audit.add_argument('--out', type=Path, help='New JSON file for the result')
    from . import qa_auto
    qa_auto.add_parsers(commands)
    sources = commands.add_parser('scanners', help='List the static scanners, AI scanners and people in use')
    sources.add_argument('--config', type=Path, help='Settings file, default evidence.toml when present')
    sources.add_argument('--git', type=Path, help='The target clone, to refuse scanners stored inside it')
    read = commands.add_parser('scan', help='Prepare each configured AI scanner and person, and start the ones set to launch')
    read.add_argument('--request', type=Path, default=Path('request.json'))
    read.add_argument('--config', type=Path, help='Settings file, default evidence.toml when present')
    read.add_argument('--git', type=Path, required=True)
    read.add_argument('--out', type=Path, default=Path('scans'))
    read.add_argument('--launch', action='store_true', help='Start AI scanners whose run setting is launch')
    live = commands.add_parser('runtime', help='Run the pinned version in a locked-down container and record what it does')
    live.add_argument('--request', type=Path, default=Path('request.json'))
    live.add_argument('--config', type=Path, help='Settings file, default evidence.toml when present')
    live.add_argument('--git', type=Path, required=True)
    live.add_argument('--only', choices=('install', 'launch'), action='append', help='Run only this runtime scanner. Repeat for more')
    live.add_argument('--out', type=Path, default=Path('runtime.json'))
    for name in ('check', 'build'):
        p = commands.add_parser(name, help='Replay original inputs against local objects')
        p.add_argument('--config', type=Path, help='Settings file, default evidence.toml when present')
        p.add_argument('--static-scanner', action='append', help='Run only this static scanner. Repeat for more')
        p.add_argument('--no-static-scanners', action='store_true', help='Run no static scanner')
        p.add_argument('response', type=Path, nargs='?', default=Path('response.json'))
        p.add_argument('--request', type=Path, default=Path('request.json'))
        p.add_argument('--git', type=Path, required=True)
        p.add_argument('--review', type=Path, action='append', default=[],
                       help='Separate reviewer decisions. Repeat for each reviewer')
        p.add_argument('--reported', type=Path, action='append', default=[],
                       help='Call sites reported by an AI scanner or a person, from qa report-site. Repeat for each reporter')
        if name == 'build':
            p.add_argument('--out', type=Path, default=Path('qa-review'))
            p.add_argument('--runtime', type=Path, help='A runtime report of the same version, from qa runtime')
            p.add_argument('--latest-tag', help='Explicit comparison with a local release tag')
            p.add_argument('--second', type=Path, action='append', default=[],
                           help='A further AI scanner or person response to the same request. Repeat for more')
        else:
            p.add_argument('--out', type=Path, help='New JSON report file, default stdout')
    site = commands.add_parser('report-site', help='Report a call site that no static scanner found')
    site.add_argument('repo', metavar='OWNER/REPO')
    site.add_argument('where', metavar='PATH:LINE', help='The line, for example src/net.go:41')
    site.add_argument('category', help='The kind of call, for example network or process')
    site.add_argument('--git', type=Path, required=True, help='A clone of the project')
    site.add_argument('--commit', help='Full commit ID, default the commit in request.json, else the checked-out commit')
    site.add_argument('--request', type=Path, default=Path('request.json'))
    site.add_argument('--name', required=True, help='Short lower-case name of the AI scanner or person who reports it')
    site.add_argument('--person', action='store_true', help='A person reports it. Without this it is labelled as an AI scanner')
    site.add_argument('--model', help='For an AI scanner: the model name, shown as self-reported')
    site.add_argument('--note', help='One line on what the call does')
    site.add_argument('--out', type=Path, default=Path('reported.json'), help='The file to create or add to')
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
    if args.operation in ('auto', 'agent-start', 'agent-save'):
        from . import qa_auto
        return qa_auto.main(args)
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
    if args.operation == 'audit':
        from . import qa_audit
        path = args.review / 'report.json' if args.review.is_dir() else args.review
        # Every built-in static scanner is on. No settings file is read, least of all one from the project.
        result = qa_audit.audit(protocol.load(path), args.git,
                                protocol.load(args.response) if args.response else None)
        if args.out:
            write(args.out, core.encode(result))
        print(qa_audit.summary(result))
        return 2 if result['differences'] else 0
    if args.operation == 'report-site':
        from . import qa_reported
        commit = args.commit
        if commit is None and args.request.is_file():
            req = protocol.load(args.request)
            core.require(isinstance(req.get('repo'), str) and req['repo'].casefold() == args.repo.casefold(),
                         'The request is for another repository')
            commit = req['commit']
        if commit is None:
            commit = inventory_git._git(args.git.resolve(), 'rev-parse', '--verify', 'HEAD^{commit}').decode('ascii').strip()
        core.require(not (args.person and args.model), 'A model name is for an AI scanner')
        data, dropped = qa_reported.add(args.out, args.repo, args.git, commit, args.where, args.category,
                                        args.name, args.person, args.note, args.model)
        last = data['call_sites'][-1]
        print(f'{args.out}: {qa_reported.count(len(data["call_sites"]))} for commit {data["commit"][:12]}, reported by '
              f'{"person" if args.person else "AI scanner"} {args.name}')
        print(f'  added {last["path"]}:{last["line"]} · {last["category"]} · {last["text"].strip()[:100]}')
        for old in dropped:
            print(f'  dropped {old["path"]}:{old["line"]}: the line no longer reads as quoted at this commit')
        print('Show it on the review page with: python3 -m portal qa build response.json --git CLONE --reported ' + str(args.out))
        return 0
    if args.operation == 'scanners':
        from . import qa_config
        config = qa_config.load(args.config)
        chosen = config.scanners(args.git)
        print('Static scanners')
        for scanner in sorted(chosen.available.values(), key=lambda s: s.name):
            state = 'on ' if chosen.on(scanner.name) else 'off'
            kind = 'built-in' if scanner.builtin else 'added'
            print(f'  {state} {scanner.name:<12} {kind:<8} {" ".join(scanner.extensions):<22} {scanner.about}')
        print('AI scanners and people' if config.readers else
              'AI scanners and people\n  none configured. Add [[ai_scanners]] or [[people]] entries to evidence.toml')
        from . import qa_run
        for reader in config.readers:
            print(f'  {reader.name:<12} {"AI scanner" if reader.kind == "model" else "person":<10} {reader.run:<7} '
                  f'{reader.model or "-":<22} {qa_run.settings(reader)}')
        return 0
    if args.operation == 'scan':
        from . import qa_config, qa_run
        config = qa_config.load(args.config)
        core.require(config.readers, 'Nothing configured. Add [[ai_scanners]] or [[people]] entries to evidence.toml')
        req = protocol.load(args.request)
        core.require(projects.local_tag(args.git, req['tag']) == req['commit'] if req['tag'] is not None else True,
                     'Release tag changed')
        args.out.mkdir(mode=0o700)
        status = 0
        for reader in config.readers:
            home = qa_run.prepare(req, reader, args.out)
            if reader.run == 'launch' and args.launch:
                try:
                    print(reader.name, 'reply saved', qa_run.launch(req, reader, home, args.git))
                except ValueError as error:
                    print(reader.name, 'failed:', error)
                    status = 2
            else:
                print(reader.name, 'prepared', home / 'HOWTO.md')
        return status
    if args.operation == 'runtime':
        from dataclasses import replace
        from . import qa_config, runtime
        chosen = qa_config.load(args.config).runtime
        if args.only:
            chosen = replace(chosen, use=tuple(n for n in runtime.NAMES if n in args.only))
        req = protocol.load(args.request)
        core.require(projects.local_tag(args.git, req['tag']) == req['commit'] if req['tag'] is not None else True,
                     'Release tag changed')
        report = runtime.run(req, args.git, chosen)
        write(args.out, core.encode(report))
        for row in report['scanners']:
            if row['state'] == 'ran':
                seen = ', '.join(f'{len(row["observations"][k]) + row["more"].get(k, 0)} {k}' for k in runtime.KINDS)
                print(f'{row["name"]:<8} ran   {seen}')
            else:
                print(f'{row["name"]:<8} {"off" if row["state"] == "off" else "nothing to run"}   {row["reason"]}')
        print(args.out)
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
    chosen = None
    if args.operation in ('check', 'build'):
        from . import qa_config
        config = qa_config.load(args.config)
        core.require(not (args.static_scanner and args.no_static_scanners), 'Choose static scanners or none, not both')
        if args.no_static_scanners or args.static_scanner:
            config = qa_config.Config(tuple(args.static_scanner or ()), config.extra, config.readers, config.runtime)
        chosen = config.scanners(args.git)
    context = {} if args.operation == 'build' else None
    reported = [protocol.load(path) for path in getattr(args, 'reported', ())]
    report = qa_check.check(req, protocol.load(args.response), args.git, page_context=context, chosen=chosen,
                            reported=reported)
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
            qa_second.attach(report, qa_check.check(req, protocol.load(path), args.git, chosen=chosen))
        if args.runtime:
            from . import runtime
            report['runtime'] = runtime.bind(protocol.load(args.runtime), req)
        args.out.mkdir(mode=0o700)
        write(args.out/'report.json', core.encode(report))
        from .qa_brief import brief
        write(args.out/'brief.json', core.encode(brief(report)))
        write(args.out/'index.html', qa_page.render(report, context).encode())
        print(args.out/'index.html')
    left = sum(len(r['left_out']) for r in report.get('reported', ()))
    if left:
        import sys
        print(f'Reported call sites left out: {left}. The line is not in this version or does not read as quoted',
              file=sys.stderr)
    return 2 if report['counts']['rejected'] or report.get('judgments', {}).get('incorrect') or left else 0
