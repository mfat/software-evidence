"""Local commands for authoring and independently inspecting evidence records."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from .core import DATA, build, load, read, require, unpack_site, validate, verify
from .refresh import refresh


def main():
    app = argparse.ArgumentParser(prog='python3 -m portal')
    actions = app.add_subparsers(dest='action', required=True)
    from . import project_cli, release_history, qa_cli, tool
    qa_cli.parser(actions)
    tool.parser(actions)
    release_history.parser(actions)
    project_cli.parser(actions)
    from . import behavior_cli
    behavior_cli.parser(actions)
    make = actions.add_parser('build', help='Compile a static site without contacting GitHub')
    make.add_argument('--out', type=Path, default=Path('dist'))
    make.add_argument('--projects',type=Path,help='Include a verified standalone repository report site')
    make.add_argument('--with-guide', action='store_true', help='Include the documentation website')
    make.add_argument('--onboarding', type=Path, help='Include the separate independent onboarding site')
    make.add_argument('--reviews', type=Path, help='Include a rebuilt source review section')
    make.add_argument('--recovery-source', type=Path, help='Source-only site used in the recovery drill')
    make.add_argument('--recovery-report', type=Path, help='Completed recovery drill JSON')
    make.add_argument('--with-releases', action='store_true', help='Include the checked data/releases archive')
    make.add_argument('--fetch-sources', action='store_true', help='Fetch exact source revisions on GitHub Actions')
    make.add_argument('--sshpilot', type=Path, help='Local clone for the architecture inventory')
    make.add_argument('--flickterm', type=Path, help='Local clone for the architecture inventory')
    make.add_argument('--with-probes', action='store_true', help='Bind isolated results from this Actions run')
    replay = actions.add_parser('reproduce', help='Recheck one source record in a local clone')
    replay.add_argument('--project', choices=('sshpilot','flickterm'),required=True)
    replay.add_argument('--git', type=Path,required=True)
    replay.add_argument('--commit',required=True)
    replay.add_argument('--id',required=True)
    freeze = actions.add_parser('archive', help='Append release records and corrections')
    freeze.add_argument('--site', type=Path, required=True)
    freeze.add_argument('--date', required=True)
    freeze.add_argument('--note', required=True)
    mode = make.add_mutually_exclusive_group()
    mode.add_argument('--profiles', type=Path, help='Opt in to declaration export with one profile per app')
    mode.add_argument('--no-trust', action='store_true', help='Omit all declarations (the default)')
    check = actions.add_parser('verify', help='Rebuild and compare the site, optionally with Git')
    check.add_argument('--published', action='store_true', help='Require the inventory and both archive heads')
    check.add_argument('--expected', help='Independent SHA-256 of SHA256SUMS')
    check.add_argument('--git', type=Path, help='Local clone with release tag')
    check.add_argument('--project')
    check.add_argument('--trust', action='store_true', help='Require validated publisher declarations')
    check.add_argument('--profiles', type=Path, help='Check declarations against independently trusted publisher profiles')
    check.add_argument('--json', action='store_true', help='Return errors as JSON too')
    inspect = actions.add_parser('inspect', help='Read one indexed record or list questions')
    inspect.add_argument('--project')
    inspect.add_argument('--question')
    inspect.add_argument('--tag')
    update = actions.add_parser('refresh', help='Check public source excerpts and refresh metadata')
    for p in (check, inspect):
        p.add_argument('--site', type=Path, default=Path('dist'))
    for p in (make, update):
        p.add_argument('--data', type=Path, default=DATA)
    args = app.parse_args()
    try:
        if args.action == "qa":
            return qa_cli.main(args)
        if args.action == 'tool':
            return tool.main(args)
        if args.action == 'behavior':
            return behavior_cli.main(args)
        if args.action == 'releases':
            return release_history.main(args)
        if args.action == 'projects':
            return project_cli.main(args)
        if args.action == 'build':
            repositories=behavior_tests=verification_trials=None
            if args.projects:
                from . import projects, project_site
                repositories,behavior_tests=project_site.read_site(
                    args.projects,projects.registry(args.data/'projects'),with_tests=True)
            onboarding_site = None
            if args.onboarding:
                from . import core, project_site
                onboarding_site = core._read_tree(args.onboarding, project_site.FORMAT)
            reviews_site = None
            if args.reviews:
                from . import core, qa_site
                reviews_site = core._read_tree(args.reviews, qa_site.FORMAT)
            recovery_data = None
            if args.recovery_source or args.recovery_report:
                require(args.recovery_source and args.recovery_report and behavior_tests,
                        'Supply a recovery source site, report and projects with behavior results')
                source, extra = project_site.read_site(args.recovery_source, with_tests=True)
                require(not extra, 'Expected a source-only recovery site')
                recovery_data = (source, read(args.recovery_report))
            profiles = read(args.profiles) if args.profiles else None
            require(not args.profiles or isinstance(profiles, dict), 'Expected a profile mapping')
            values, snapshot = load(args.data)
            scans = None
            if args.fetch_sources or args.sshpilot or args.flickterm:
                from .architecture import collect
                local = None
                if args.sshpilot or args.flickterm:
                    require(args.sshpilot and args.flickterm, 'Supply both local clones')
                    local = dict(sshpilot=args.sshpilot, flickterm=args.flickterm)
                validate(values, snapshot)
                scans = collect(values, snapshot, fetch=args.fetch_sources, local=local)
            execution = pilot = agent_inputs = auto_history = generated_tests = desktop_tests = None
            if args.with_probes:
                from .core import decode
                from .probe_runner import validate as validate_results
                execution=decode(os.environ['EVIDENCE_PROBES'].encode())
                validate_results(execution,values['projects'],live=True)
                pilot=decode(os.environ['EVIDENCE_PILOT'].encode())
                from .matrix import agree
                generated_tests=agree(decode(os.environ['GENERATED_CASES'].encode()),
                                      os.environ['REGENERATED_DIGEST'])
                from . import desktop
                desktop_tests=desktop.agree(decode(os.environ['DESKTOP_TESTS'].encode()),
                                            os.environ['DESKTOP_REPLAY'])
                from .agent_site import collect as collect_requests
                agent_inputs = collect_requests
                from .automatic_site import load_history
                auto_history = load_history()
                if args.projects:
                    from . import trials
                    verification_trials=trials.hosted()
            pin = build(args.out, values, snapshot, profiles=profiles, no_trust=args.no_trust,
                        scans=scans, execution=execution, pilot=pilot, agent_inputs=agent_inputs, auto_history=auto_history,
                        generated_tests=generated_tests,desktop_tests=desktop_tests,repositories=repositories,
                        behavior_tests=behavior_tests,verification_trials=verification_trials,
                        with_releases=args.with_releases, recovery_data=recovery_data,
                        onboarding_site=onboarding_site, with_guide=args.with_guide, reviews_site=reviews_site)
            print(f'Built {args.out}/index.html\nSHA-256 of SHA256SUMS  {pin}')
            if profiles is None:
                print('Declarations omitted. Supply --profiles to export TRUST.md.')
        elif args.action == 'reproduce':
            from .generated import reproduce
            print(json.dumps(reproduce(args.project,args.git,args.commit,args.id),indent=2))
        elif args.action == 'archive':
            from .archive import capture
            approved = read(DATA / 'publishers.json')
            require(isinstance(approved, dict), 'Expected configured publisher profiles')
            verify(args.site, trust=True, profiles=approved)
            require('history' in read(args.site / 'catalog.json'), 'This publisher cannot extend the reference archive')
            digests = capture(args.site, DATA/'archive', date=args.date, note=args.note,
                              plans=read(DATA/'architecture.json'))
            print(json.dumps({'new_entries': digests}))
        elif args.action == 'verify':
            require(bool(args.project) == bool(args.git), 'Use --project and --git together')
            profiles = read(args.profiles) if args.profiles else None
            require(not args.profiles or isinstance(profiles, dict), 'Expected a profile mapping')
            if args.published:
                approved = read(DATA / 'publishers.json')
                require(isinstance(approved, dict) and (profiles is None or profiles == approved),
                        'Publication requires the configured publisher profiles')
                profiles = approved
            report = verify(args.site, args.expected, trust=args.trust, profiles=profiles,
                            git=args.git, project=args.project)
            if args.published:
                from .archive import ensure_current
                require(report.get('inventory'), 'Missing source inventory')
                if os.environ.get('GITHUB_ACTIONS')=='true':
                    from .probe_runner import validate as validate_results
                    site_files,catalog,data,_,_=unpack_site(args.site)
                    from . import projects, project_site
                    require('guide' in catalog, 'Missing documentation')
                    require('release_history' in catalog, 'Missing release history')
                    require('repositories' in catalog,'Missing registered repositories')
                    actual=project_site.restore(site_files,project_site.PREFIX)
                    require({k:r['project'] for k,r in actual.items()}==projects.registry(DATA/'projects'),
                            'Published registry mismatch')
                    from . import behavior
                    from . import project_identity, trials
                    require('verification_trials' in catalog and read(args.site/trials.PATH)==trials.hosted(),
                            'Published trials differ from the read-only workers')
                    where=project_identity.origin()
                    project_identity.check_revision(where)
                    from . import onboarding
                    onboarding.verify_publication(site_files, catalog, where, os.environ['ONBOARDING_MANIFEST'])
                    require('recovery' in catalog and read(args.site/'recovery/report.json')['origin']==where,
                            'Missing or mismatched standalone recovery drill')
                    require(all(r['origin']==where for r in actual.values()),'Wrong source workflow attempt')
                    measured=project_site.restore_tests(site_files,project_site.PREFIX)
                    trusted=behavior.hosted(projects.registry(DATA/'projects'),DATA/'behavior')
                    require(measured==trusted,'Published outcomes differ from the replayed tests')
                    require('agents' in catalog and 'automatic_evidence' in catalog, 'Missing independent agent inputs')
                    from .core import encode, decode
                    from . import matrix
                    require('generated_tests' in catalog,'Missing generated tests')
                    matrix.agree(decode(site_files[matrix.PATH])['execution'],os.environ['REGENERATED_DIGEST'])
                    from . import desktop
                    require('desktop_tests' in catalog,'Missing desktop results')
                    desktop.agree(decode(site_files[desktop.PATH])['execution'],os.environ['DESKTOP_REPLAY'])
                    from .automatic_site import load_history, restore
                    archived, saved = load_history()
                    published, items = restore(site_files)
                    require(archived==published and sorted(map(encode,items))==sorted(map(encode,saved)),
                            'Published history differs from the checked data branch')
                    from .investigations import validate as validate_investigations
                    receipt=read(args.site/'architecture/probes.json')
                    validate_results(receipt,data['projects'],live=True)
                    validate_investigations(read(args.site/'investigations/report.json')['execution'],receipt['origin'])
                ensure_current(args.site, DATA/'archive')
                report['archive'] = 'current'
            print(json.dumps(report, indent=2))
            return {'mismatch': 1, 'incomplete': 2}.get(report['git'], 0)
        elif args.action == 'inspect':
            _, _, data, _, _ = unpack_site(args.site)
            rows = [r for r in data['entries'] if (not args.project or args.project == r['project'])
                    and (not args.tag or args.tag == r['release']['tag'])
                    and (not args.question or args.question == r['id'])]
            require(rows, 'No matching question at that revision')
            print(json.dumps(rows[0] if args.question else [
                dict(project=r['project'], tag=r['release']['tag'], id=r['id'], question=r['question'])
                for r in rows], ensure_ascii=False, indent=2))
        elif args.action == 'refresh':
            data = read(args.data/'records.json')
            new = refresh(data, check_bytes=True)
            validate(data, new)
            with tempfile.TemporaryDirectory(dir=args.data) as tmp:
                stage = Path(tmp)/'snapshot.json'
                stage.write_bytes((json.dumps(new, indent=2, ensure_ascii=False)+'\n').encode())
                os.replace(stage, args.data/'snapshot.json')
            print('Snapshot refreshed. Rebuild to display the new observation.')
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError) as exc:
        # Local paths, agent replies and malformed field names can be private.
        if args.action in ('projects', 'behavior', 'qa') and isinstance(exc, OSError):
            message = f'{type(exc).__name__} while accessing a file. Check paths and permissions.'
        elif args.action in ('projects', 'behavior') and args.operation in ('proposal', 'propose'):
            message = 'Proposal rejected. Check the original request, reply format and source selection.'
        else:
            message = f'{type(exc).__name__} {exc}'
        if getattr(args, 'json', False):
            print(json.dumps({'error': message}))
        else:
            print(message, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
