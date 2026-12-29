"""Replay the rehearsal answers with the exact generator and two previously approved plans."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import build_opener

from portal import inventory_git, projects
from portal.core import BASE, DATA, decode, encode, read, require, sha
from portal.refresh import _NoRedirect
from tools.check_release_urls import _fetch
from tools.replay_answers import clone_tag

GENERATOR = '4b012cdab31b2194da982625900a7d0cb1fb9997'
ORIGIN = 'mfat/software-evidence@52511406300.1'
URL = 'https://mfat.github.io/software-evidence/releases/'
TRIALS = (
    ('a', '40e7b525f2f33471fedf590c0a75e29ec2998a8461f0c50a56121c781d55b548'),
    ('b', '513caf737a9602dbf158262eba8aac200df7f1b56e3d50096539e5a16181ceae'),
)


def replay(generator):
    root = generator.resolve()
    require(inventory_git._git(root, 'rev-parse', '--verify', 'HEAD').decode().strip() == GENERATOR,
            'Use a trusted checkout at the measurement revision')
    opener = build_opener(_NoRedirect())
    prior = set()
    for stage, plan_digest in TRIALS:
        # The plan and project come only from the pinned checkout. Downloaded data
        # cannot choose a runner, project, file, function, command or input.
        plan = read(root / 'fixtures/release-history' / (stage + '.json'))
        require(sha(encode(plan)) == plan_digest, 'Unexpected approved plan')
        pin = projects.pin(plan['project'])
        hashes = read(BASE / 'evidence/3a' / ('manifest-' + stage + '.json'))['files']
        name, = [k for k in hashes.keys() - prior if k.endswith('/answer.json')]
        prior = set(hashes)
        bundle = read(DATA / 'releases/entries' / (name.split('/')[1] + '.json'))
        ident = bundle['evidence']['answer']['id']
        require(bundle['evidence']['plan'] == plan and sha(encode(bundle['evidence']['answer'])) == hashes[name],
                'Wrong checkpoint for the selected plan')
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            repo = work / 'tag.git'
            clone_tag(repo, pin)
            for folder, doc in (('registry', pin), ('plans', plan)):
                (work / folder).mkdir()
                (work / folder / (pin['id'] + '.json')).write_bytes(encode(doc))
            for leaf in ('report.json', 'answer.json'):
                path = name.removesuffix('answer.json') + leaf
                digest, raw = _fetch(opener, URL, path, hashes[path], None)
                report = work / leaf
                report.write_bytes(raw)
                answer = leaf == 'answer.json'
                command = [sys.executable, '-B', '-S', '-m', 'portal', 'projects',
                           'verify-answer' if answer else 'verify', '--project', pin['id'],
                           '--registry', str(work/'registry'), '--git', str(repo),
                           '--report', str(report), '--expected', digest, '--publication', ORIGIN]
                if answer:
                    command.extend(['--plans', str(work/'plans'), '--id', ident])
                verdict = decode(subprocess.check_output(command, cwd=root, timeout=420, stdin=subprocess.DEVNULL))
                checks = verdict['verification']
                require(verdict['publication_check'] == 'match' and verdict['sha256'] == digest
                        and checks['independent_digest'] == checks['source_replay'] == 'match'
                        and checks['behavioral_replay'] == ('match' if answer else 'not_applicable'),
                        'Archived replay failed')
                print(pin['tag'], leaf, checks, digest, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generator', type=Path, required=True)
    replay(parser.parse_args().generator)
