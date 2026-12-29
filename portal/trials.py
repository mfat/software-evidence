"""The expected results of the verifier's own trials. Never run a supplied example here."""
import os
import re

from . import behavior_container as worker, project_identity as identity, trial_page
from .core import DIGEST, decode, encode, require, sha

SCHEMA='software-evidence/verification-trials/1'
FIXTURE='8a545053e7c0112c4102d429c7d4a76a0635e3eb'
PATH='verification/report.json'
PAGE='verification/index.html'
EDITS=('file','tag','control','project','platform','generator')
ORDER=('good',*EDITS,'moved_tag','redated','retained','failed','missing','error')


def expected(scenario):
    """A zero exit describes agreement. A reproducible error must stay an error."""
    matched=dict(internal_consistency='match',independent_digest='match',source_replay='match',
                 behavioral_replay='match',expectation='supported')
    stopped=dict(internal_consistency='mismatch',independent_digest='not_supplied',
                 source_replay='not_run',behavioral_replay='not_run',expectation='unavailable')
    if scenario in EDITS:
        return 1,scenario+'_mismatch',stopped
    if scenario=='missing':
        return 1,'missing_case',stopped
    if scenario=='moved_tag':
        return 1,'source_unavailable',dict(matched,source_replay='unavailable',behavioral_replay='not_run')
    if scenario=='retained':
        return 1,'digest_mismatch',dict(stopped,internal_consistency='not_run',independent_digest='mismatch')
    if scenario=='redated':
        return 0,'match',dict(matched,independent_digest='not_supplied')
    require(scenario in ('good','failed','error'),'Unknown verifier trial')
    return 0,'match',dict(matched,expectation='supported' if scenario=='good' else scenario)


def validate(report):
    require(type(report) is dict and set(report)=={'schema','origin','observed_at','generator_sha256',
            'fixture_commit','platform','image','trials'} and report['schema']==SCHEMA
            and report['generator_sha256']==identity.generator_digest()
            and report['fixture_commit']==FIXTURE and report['platform']==worker.PLATFORM
            and report['image']==worker.IMAGE,'Invalid verifier trial identity')
    identity.validate_origin(report['origin'])
    identity.timestamp(report['observed_at'])
    rows=report['trials']
    require(type(rows) is list and len(rows)==len(ORDER),'Incomplete verifier trials')
    hashes={}
    for scenario,row in zip(ORDER,rows,strict=True):
        code,reason,checks=expected(scenario)
        require(type(row) is dict and re.fullmatch(DIGEST,row['sha256'])
                and encode(row)==encode(dict(scenario=scenario,exit_code=code,reason=reason,
                                             verification=checks,sha256=row['sha256'])),
                'Unexpected verifier outcome for '+scenario)
        hashes[scenario]=row['sha256']
    require(hashes['good']==hashes['moved_tag'] and hashes['redated']==hashes['retained']
            and len(set(hashes.values()))==len(ORDER)-2,'Wrong trial inputs or retained digest')
    return report


def comparison(report):
    """The workers have different clocks. Everything else, including trial input hashes, must agree."""
    validate(report)
    return sha(encode({k:v for k,v in report.items() if k!='observed_at'}))


def hosted():
    raw=os.environ['VERIFICATION_TRIALS'].encode()+b'\n'
    require(len(raw)<=32768,'Oversized trial results')
    report=decode(raw)
    require(encode(report)==raw and report['origin']==identity.origin()
            and comparison(report)==os.environ['VERIFICATION_REPLAY'],
            'The two trial suites or publishing attempts differ')
    return report


def publish(files,report,where):
    validate(report)
    require(where and report['origin']==where,'Wrong verifier trial publication')
    files[PATH]=encode(report)
    files[PAGE]=trial_page.render(report)
    return dict(path=PATH,sha256=sha(files[PATH]),page=PAGE,page_sha256=sha(files[PAGE]))
