"""Read on stdin in the tested checkout. Rebuild the dated publication from Git."""
import argparse
from pathlib import Path

from portal import behavior, onboarding, project_identity, project_site, projects
from portal.core import encode, read, require, sha, write_tree
from tools.replay_onboarding import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('proof', type=Path)
    parser.add_argument('pip', type=Path)
    parser.add_argument('redis', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--behavior', action='store_true', help='Also rerun the reviewed pair in Docker')
    args = parser.parse_args()
    proof = read(args.proof)
    where = proof['origin']
    project_identity.check_revision(where)
    require(not args.out.exists() and not args.out.is_symlink(), 'Choose a fresh output path')
    pins, plans, selected = onboarding.inputs()
    saved = read(args.proof.parent / '4b' / 'behavior.json')
    expected = proof['publication']['files']
    require(sha(encode(saved)) == expected['pip/behavior.json'] and saved['origin'] == where,
            'Changed observation or workflow')
    reports = {}
    clones = dict(pip=args.pip, redis=args.redis)
    for key, pin in pins.items():
        snapshot = proof['projects'][key]['snapshot']
        reports[key] = projects.collect(pin, snapshot, clones[key], origin=where)
    behavior.unpack(saved, reports['pip'], plans['pip'])
    files = project_site.render(reports, tests={'pip': saved}, collection=onboarding.NAME,
                                observations=selected)
    require({path: sha(raw) for path, raw in files.items() if path != '.nojekyll'} == expected
            and sha(files['SHA256SUMS']) == proof['publication']['manifest_sha256'],
            'The rebuilt files differ from the retained publication')
    write_tree(args.out, files, project_site.FORMAT)
    print('Rebuilt', len(expected), 'public files including SHA256SUMS', expected['SHA256SUMS'], flush=True)
    for key, pin in pins.items():
        path = key + '/report.json'
        for ident in (None, selected[key]):
            verdict = verify(pin, clones[key], where, args.out / path, expected[path], 'report', ident)
            if ident:
                require(verdict['revision'] == 'release' and verdict['call']['id'] == ident
                        and sha(encode(verdict['call'])) == proof['projects'][key]['replay']['call_sha256'],
                        'Wrong release observation')
        print(key, 'complete report and individual source observation matched', selected[key], flush=True)
    if not args.behavior:
        print('Used the saved Python measurement. No target code ran.')
        return
    answer = proof['projects']['pip']['replay']['answer_id']
    for op, path, ident in [('behavior', 'pip/behavior.json', None),
                            ('answer', 'pip/answer-' + answer + '.json', answer)]:
        verdict = verify(pins['pip'], args.pip, where, args.out / path, expected[path], op, ident)
        require(verdict.get('replayed_cases', verdict.get('counts', {}).get('cases')) == 2,
                'Missing example or control')
        print('pip', op, 'reproduced the example and control')


if __name__ == '__main__':
    main()
