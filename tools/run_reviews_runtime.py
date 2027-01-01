"""Run the runtime scanners on every selected source review and save one report per review.

This runs code from the reviewed projects, inside the locked-down container of portal.runtime.
Run it only in a job that cannot write to the site and holds no secret. A project that fails
is reported and skipped, so the others still get their report.
"""
import argparse
from pathlib import Path
import sys
import tempfile

from portal import core, qa_site, runtime
from tools.build_reviews import fetch


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New output directory')
    parser.add_argument('--engine', choices=runtime.ENGINES)
    args = parser.parse_args(argv)
    plan = qa_site.selection()
    args.out.mkdir(mode=0o755)
    failed = 0
    with tempfile.TemporaryDirectory() as tmp:
        for row in plan['reviews']:
            slug = row['slug']
            try:
                clone = fetch(row['repo'], {row['tag']}, Path(tmp) / slug)
                chosen = runtime.Settings(engine=args.engine, launch=tuple(row.get('launch', ())))
                report = runtime.run(qa_site._request(row['repo'], row['tag'], clone), clone, chosen)
            except (ValueError, OSError, KeyError) as error:
                failed += 1
                print(f'{slug}: no runtime report · {type(error).__name__} {str(error)[:300]}')
                continue
            (args.out / (slug + '.json')).write_bytes(core.encode(report))
            for item in report['scanners']:
                if item['state'] == 'ran':
                    seen = ', '.join(f'{len(item["observations"][k]) + item["more"].get(k, 0)} {k}' for k in runtime.KINDS)
                    ends = ' '.join('timeout' if c['timed_out'] else f'exit {c["exit"]}' for c in item['commands'])
                    print(f'{slug}: {item["name"]} ran ({ends}) · {seen}')
                else:
                    print(f'{slug}: {item["name"]} {item["state"]} · {item["reason"]}')
    print(f'{len(plan["reviews"]) - failed} of {len(plan["reviews"])} runtime reports written')
    return 0


if __name__ == '__main__':
    sys.exit(main())
