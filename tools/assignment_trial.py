"""Generate and independently replay all of the assignment trial's public CLI inputs."""
import argparse
from pathlib import Path
import subprocess
import sys

from portal import core, project_identity

ROOT = core.DATA/'qa/assignments'


def identity():
    files = [ROOT/'PROTOCOL.md',ROOT/'pins.json',core.DATA/'qa/questions.json',core.DATA/'qa/behavior.json']
    return dict(generator=project_identity.generator_digest(),
                inputs={str(p.relative_to(core.BASE)):core.sha(p.read_bytes()) for p in files})


def invoke(*argv):
    subprocess.run([sys.executable,'-m','portal','qa',*argv],cwd=core.BASE,check=True,
                   stdout=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('clones', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--readings', type=Path)
    args = parser.parse_args()
    core.require(core.read(ROOT/'freeze.json')==identity(),'Use the frozen trial revision')
    base = args.output.resolve()
    base.mkdir(mode=0o700)
    for pin in core.read(ROOT/'pins.json'):
        key = pin['repo'].split('/')[1]
        clone = (args.clones/key).resolve()
        out = base/key
        out.mkdir()
        request = out/'request.json'
        invoke('export',pin['repo'],'--git',clone,'--tag',pin['tag'],'--behavior','--out',request)
        core.require(core.read(request)['commit']==pin['commit'],'Pin moved')
        invoke('assign','--git',clone,'--request',request,'--out',out/'pack')
        if args.readings:
            readers = []
            for name in ['A','B']:
                d = args.readings.resolve()/name
                readers.extend(['--reader',name,d/(key+'.blind'),d/(key+'.work')])
            invoke('reconcile','--git',clone,'--request',request,*readers,'--out',out/'site')
            core.require(core.read(out/'site/report.json')['assignment']==core.read(out/'pack/assignment.json'),
                         'Rebuilt assignment changed')


if __name__ == '__main__':
    main()
