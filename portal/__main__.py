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
    make = actions.add_parser('build', help='Compile a static site without contacting GitHub')
    make.add_argument('--out', type=Path, default=Path('dist'))
    mode = make.add_mutually_exclusive_group()
    mode.add_argument('--profiles', type=Path)
    mode.add_argument('--no-trust', action='store_true')
    check = actions.add_parser('verify', help='Rebuild and compare the site, optionally with Git')
    check.add_argument('--expected', help='Independent SHA-256 of SHA256SUMS')
    check.add_argument('--git', type=Path, help='Local clone with release tag')
    check.add_argument('--project')
    check.add_argument('--trust', action='store_true', help='Run upstream declaration checks')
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
        if args.action == 'build':
            profiles = read(args.profiles) if args.profiles else None
            require(not args.profiles or isinstance(profiles, dict), 'Expected a profile mapping')
            pin = build(args.out, *load(args.data), profiles=profiles, no_trust=args.no_trust)
            print(f'Built {args.out}/index.html\nSHA-256 of SHA256SUMS  {pin}')
            if not args.no_trust and profiles is None:
                print('Demo TRUST.md only. Use --no-trust or --profiles before publishing.')
        elif args.action == 'verify':
            require(bool(args.project) == bool(args.git), 'Use --project and --git together')
            report = verify(args.site, args.expected, trust=args.trust, git=args.git, project=args.project)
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
        message = f'{type(exc).__name__} {exc}'
        if getattr(args, 'json', False):
            print(json.dumps({'error': message}))
        else:
            print(message, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
