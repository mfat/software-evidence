"""Rebuild the dated reader trial from Git. Read on stdin from the tested checkout."""
import argparse
from pathlib import Path

from portal import behavior, onboarding, project_identity, project_site, projects
from portal.core import encode, read, require, sha, write_tree
from tools.replay_onboarding import verify
from tools.check_reader_privacy import check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('proof', type=Path)
    parser.add_argument('pip', type=Path)
    parser.add_argument('redis', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    proof = read(args.proof)
    origin = proof['origin']
    project_identity.check_revision(origin)
    require(not args.out.exists() and not args.out.is_symlink(), 'Choose a new output directory')
    pins, plans, selected = onboarding.inputs()
    saved = read(args.proof.parent / '4c/behavior.json')
    agent_path = args.proof.parent / '4c/agent.json'
    require(sha(agent_path.read_bytes()) == proof['agent_sha256'], 'Different agent reading')
    agent = read(agent_path)
    expected = proof['publication']['files']
    require(saved['origin'] == origin and sha(encode(saved)) == expected['pip/behavior.json'],
            'Changed Python measurement')
    clones = dict(pip=args.pip, redis=args.redis)
    reports = {key: projects.collect(pin, proof['snapshots'][key], clones[key], origin=origin)
               for key, pin in pins.items()}
    behavior.unpack(saved, reports['pip'], plans['pip'])
    files = project_site.render(reports, tests={'pip': saved}, collection=onboarding.NAME,
                                observations=selected)
    require({p: sha(raw) for p, raw in files.items() if p != '.nojekyll'} == expected
            and expected['SHA256SUMS'] == proof['browser']['manifest_sha256'],
            'Reconstructed site differs from the browser trial')
    for raw in files.values():
        check(raw)
    write_tree(args.out, files, project_site.FORMAT)
    for key, pin in pins.items():
        path = key + '/report.json'
        result = verify(pin, clones[key], origin, args.out / path, expected[path], 'report', selected[key])
        packet = read(args.out / key / 'agent.json')
        require(result['call'] == packet['record'] and result['revision'] == 'release'
                and result['call']['id'] == selected[key], 'Agent selection mismatch')
        view = agent['projects'][key]
        require(view['project'] == pin and view['source'] == result['call'], 'Different source reading')
        for answer in view['answers']:
            name = key + '/answer-' + answer['id'] + '.json'
            public = read(args.out / name) if name in files else {}
            require(answer['sha256'] == expected.get(name) and all(answer[k] == public[k]
                    for k in ('id', 'source', 'cases', 'answer', 'limit', 'status')), 'Different test reading')
        print(key, pin['tag'], result['commit'], selected[key], 'matched')
    print(len(expected), 'public files reproduced with the saved Python result. No target code ran.')
    print('Manifest SHA-256', expected['SHA256SUMS'])


if __name__ == '__main__':
    main()
