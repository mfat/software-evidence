"""Measure the two fixed history samples without ever starting the application."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from portal import behavior, project_identity as identity, project_scan, projects, project_answer
from portal.core import BASE, encode, read, require, sha
from tools.replay_answers import clone_tag

PLANS = BASE / 'fixtures' / 'release-history'


def inputs(plan, data, execution, origin, observed):
    pin = plan['project']
    target, = plan['targets']
    entries = [(target['path'], target['blob'], data, '')]
    behavior.approved_sources(plan, pin, entries)
    inventory = project_scan.scan(pin['id'], pin['commit'], entries)
    # No moving branch participates in this question. HEAD is the tagged tree.
    snap = dict(commit=pin['commit'], branch='HEAD', latest_tag=None,
                latest_commit=None, checked_at=observed)
    report = projects.assemble(pin, snap, inventory, inventory, origin=origin)
    result = behavior.report(plan, execution, origin, observed_at=observed)
    behavior.unpack(result, report, plan)
    answer, = project_answer.records(result)
    return dict(report=report, result=result, answer=answer, plan=plan)


def measure(reverse=False):
    where = identity.origin()
    identity.check_revision(where)
    for name in ('b', 'a') if reverse else ('a', 'b'):
        plan = read(PLANS / (name + '.json'))
        pin = plan['project']
        behavior.validate_plan(plan, pin)
        with TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'release.git'
            clone_tag(repo, pin)
            execution = behavior.execute(plan, pin, repo, reverse=reverse)
            (_, _, data, skip), = behavior.release_files(pin, repo)
            require(not skip, 'Unavailable release file')
            stamp = identity.now()
            docs = inputs(plan, data, execution, where, stamp)
            require(projects.collect(pin, docs['report']['snapshot'], repo,
                                     origin=where) == docs['report'], 'Source scan differs')
            receipt = dict(name=name, reverse=reverse, origin=where, observed_at=stamp,
                           execution=execution, sha256=sha(encode(docs)))
            print('Measured release', encode(receipt).decode().strip(), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reverse', action='store_true')
    measure(**vars(parser.parse_args()))
