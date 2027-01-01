"""Replay bounded source readings. Never import a target or execute a submitted command."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from portal import core, inventory_git, project_identity, qa_protocol as protocol

ROOT = core.DATA / 'qa/trial'


def locked():
    freeze = core.read(ROOT / 'freeze.json')
    core.require(freeze.pop('generator') == project_identity.generator_digest(),
                 'Use the frozen generator revision for this trial')
    for path, digest in freeze.items():
        core.require(core.sha((core.BASE/path).read_bytes()) == digest, 'Changed frozen inputs')


def transcribe(req, choices, clone, reader):
    answers = {q['id']: dict(id=q['id'], status='unsure', claims=[], searches=[],
                             limits='Insufficient source reviewed to answer this question.')
               for q in req['questions']}
    for key, spans, answer in choices:
        citations = []
        for span in spans.split(','):
            path, lines = span.rsplit(':', 1)
            first, last = map(int, lines.split('-'))
            protocol.path(path)
            raw = inventory_git._git(clone, 'cat-file', 'blob', req['commit']+':'+path)
            text = b'\n'.join(raw.split(b'\n')[first-1:last]).decode('utf-8')
            citations.append(dict(path=path, start=first, end=last, text=text))
        a = answers[key]
        a.update(status='found', limits='Selected source only. Other paths, defaults and execution remain open.')
        a['claims'].append(dict(answer=answer, citations=citations))
    return dict(request_sha256=req['request_sha256'], agent=reader, answers=list(answers.values()))


def run(args, pin, rows):
    key = pin['repo'].split('/')[1]
    clone = (args.clones/key).resolve()
    out = (args.out/key).resolve()
    out.mkdir(parents=True, exist_ok=False)
    cmd = [sys.executable, '-m', 'portal', 'qa']
    def invoke(*argv):
        subprocess.run([*cmd, *argv, '--git', clone], cwd=core.BASE, check=True, stdout=subprocess.DEVNULL)
    request = out/'request.json'
    invoke('export', pin['repo'], '--tag', pin['tag'], '--behavior', '--out', request)
    req = protocol.load(request)
    core.require(req['commit'] == pin['commit'], 'Pin changed')
    reply = transcribe(req, [r[1:] for r in rows if r[0] == key], clone,
                       dict(name=args.reader, version=args.version))
    response = out/'response.json'
    response.write_bytes(core.encode(reply))
    invoke('check', response, '--request', request, '--out', out/'checked.json')
    invoke('build', response, '--request', request, '--out', out/'site')
    core.require((out/'checked.json').read_bytes() == (out/'site/report.json').read_bytes(),
                 'Replay and page data differ')
    return summarize(pin, core.read(out/'checked.json'))


def summarize(pin, report):
    answers = report['answers']
    claims = [c for a in answers for c in a['claims']]
    refs = [r for c in claims for r in c['citations']]
    counts = report['counts']
    return dict(repo=pin['repo'], group=pin['group'], request=report['request']['request_sha256'],
                response=report['response_sha256'], report=core.sha(core.encode(report)),
                standard=sum(a['status'] != 'unsure' for a in answers[:15]),
                behavior=sum(a['status'] != 'unsure' for a in answers[15:]),
                unsure=sum(a['status'] == 'unsure' for a in answers),
                flagged_findings=sum(a['status'] == 'found' and a['flags'] != [] for a in answers),
                references=len(refs), files=report['files'], skipped=len(report['skipped']),
                analyzer=report['analyzer'], **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('clones', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--choices', type=Path, default=ROOT/'reader.tsv')
    parser.add_argument('--reader', default='Codex')
    parser.add_argument('--version', default='GPT-6')
    args = parser.parse_args()
    locked()
    pins = core.read(ROOT/'pins.json')
    rows = [line.split('\t') for line in args.choices.read_text().splitlines()]
    core.require({r[0] for r in rows} == {p['repo'].split('/')[1] for p in pins}, 'Missing readings')
    args.out.mkdir(mode=0o700)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda pin: run(args, pin, rows), pins))
    (args.out/'results.json').write_bytes(core.encode(results))


if __name__ == '__main__':
    main()
