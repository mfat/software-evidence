"""Small, replayable answers derived from approved pairs in a release behavior plan.

Rendering never executes application code. The explicit CLI replay resolves the
target exclusively against the operator's trusted plan and checks the tag again.
"""
import json
import re
from urllib.parse import urlsplit

from . import behavior, behavior_agent, projects, project_identity as identity
from .core import DIGEST, decode, encode, require, sha

SCHEMA='software-evidence/answer/2'
# The ID describes the question and examples, independently of the record format.
QUESTION_NAMESPACE='software-evidence/answer/1'


def _select(group):
    """Choose without consulting the observed outcomes. Never search for a pass."""
    cases=group['cases']
    for i in range(0,len(cases),2):
        first,second=cases[i:i+2]
        a,b=(urlsplit(json.loads(c['input'])) for c in (first,second))
        if (a.query and a.netloc and b.netloc and a.scheme==b.scheme
                and not b.query and a.path and b.path
                and [a.path,b.path]==[json.loads(c['expected']) for c in (first,second)]):
            return 'path',i
    return 'pair',0


def _identity(project,group):
    kind,i=_select(group)
    definition=[{k:c[k] for k in ('id','input','expected','control')}
                for c in group['cases'][i:i+2]]
    # Publication, runner, observed outcomes and branch tip are deliberately
    # outside the question ID. Pin those separately in the record bytes.
    key=dict(schema=QUESTION_NAMESPACE,project=project['id'],repo=project['repo'],
                  tag=project['tag'],commit=project['commit'],kind=kind,
                  target={k:group[k] for k in behavior.FIELDS},examples=definition)
    return sha(encode(key)),kind,i


def _wording(kind,group,pair,status):
    example,control=pair
    if kind=='path':
        stream=urlsplit(json.loads(example['input'])).scheme in ('rtsp','rtsps','rtmp')
        noun='stream path' if stream else 'URL path'
        question=f'Does this function keep the query string when it returns a {noun}?'
        answer=(f'No, for the URL shown below it returned only {example["expected"]}. '
                f'The control returned {control["expected"]}.')
        limit=('This checks only the returned paths for these two synthetic URLs. '
               'A caller could still keep, log or send the original URL, including its query string. '
               'No live stream, server or log destination was tested.')
    else:
        question=f'What does {group["function"]} return for {example["input"]} and the control?'
        answer=(f'It returned {example["expected"]} for {example["input"]} '
                f'and {control["expected"]} for {control["input"]}.')
        limit=('Only these two inputs and this isolated return value are covered. '
               'Callers may use or transform the result differently. Other inputs and '
               'the full application are outside this answer.')
    if status=='error':
        answer='The answer is unknown. At least one of the two checks could not run to completion.'
    elif status=='failed':
        answer='The prediction was not confirmed. At least one of the two return values or types differed.'
    return question,answer,limit


def _record(project,group,plan_sha256,image,origin,observed_at,collection=None):
    ident,kind,i=_identity(project,group)
    pair=group['cases'][i:i+2]
    labels={c['outcome'] for c in pair}
    status='error' if 'error' in labels else 'failed' if 'fail' in labels else 'supported'
    question,answer,limit=_wording(kind,group,pair,status)
    request=behavior_agent.request(project,group)
    source=dict(request['target'],url=request['source_url'])
    anchor='fn-'+sha(encode([group[k] for k in ('path','function','contract')]))[:20]
    key=project['id']
    replay=(f'python3 -m portal projects verify-answer --project {key} --git ../{key} '
            f'--report answer-{ident}.json --id {ident}' + identity.replay_options(collection, behavior=True))
    return dict(schema=SCHEMA,id=ident,project=project,source=source,
                question=question,answer=answer,limit=limit,status=status,cases=pair,
                function_outcomes={case['id']:case['outcome'] for case in group['cases']},
                plan_schema=behavior.PLAN,plan_sha256=plan_sha256,image=image,
                **identity.metadata(origin,observed_at,image=image,expectation=status),
                request_sha256=group['proposal']['request_sha256'],
                reply_sha256=group['proposal']['reply_sha256'],behavior_anchor=anchor,replay=replay)


def records(report, *, collection=None):
    """Caller checks the complete behavior report against the source inventory first."""
    return [_record(report['project'],g,report['plan_sha256'],report['image'],report['origin'],report['observed_at'],collection)
            for g in report['results'] if g['contract']==behavior_agent.CONTRACT]


def _from_execution(plan,scoped,execution,origin,observed_at,collection=None):
    measured=behavior.report(scoped,execution,origin,observed_at=observed_at)
    return _record(plan['project'],measured['results'][0],sha(encode(plan)),plan['image'],origin,observed_at,collection)


def verify(path,ident,project,plan,clone,expected=None,*,checks=None,collection=None):
    """Accept no programs, command lines, paths or case definitions from the record."""
    require(re.fullmatch(DIGEST,ident),'Expected a full answer ID')
    require(path.is_file() and path.stat().st_size<=1024**2,'Expected a small answer record')
    raw=path.read_bytes()
    if checks is None:
        checks=identity.Verification(True,expected)
    checks.digest(raw)
    saved=decode(raw)
    require(encode(saved)==raw and saved.get('schema')==SCHEMA and saved.get('id')==ident,
            'Expected the original answer for this ID')
    projects.pin(project)
    behavior.validate_plan(plan,project)
    checks.require(saved['project']['tag']==project['tag'],'tag_mismatch','Release tag differs')
    checks.require(saved['project']==project,'project_mismatch','Project registration differs')
    require(saved['plan_sha256']==sha(encode(plan)),'Answer does not match the approved plan')
    matches=[t for t in plan['targets'] if t['contract']==behavior_agent.CONTRACT
             and _identity(project,t)[0]==ident]
    require(len(matches)==1,'No matching answer in the approved plan')
    target=matches[0]
    scoped=dict(plan,targets=[target])
    codes={v:k for k,v in behavior.STATES.items()}
    saved_labels=saved.get('function_outcomes')
    cases=saved.get('cases')
    checks.require(type(cases) is list and len(cases)>=2
                   and all(type(c) is dict and 'outcome' in c for c in cases)
                   and type(saved_labels) is dict and all(c['id'] in saved_labels for c in target['cases']),
                   'missing_case','Missing case or outcome in the saved answer')
    states=''.join(codes[saved_labels[c['id']]] for c in target['cases'])
    previous=dict(plan_sha256=sha(encode(scoped)),states=[states])
    origin=saved['origin']
    observed_at=identity.timestamp(saved['observed_at'])
    canonical=_from_execution(plan,scoped,previous,origin,observed_at,collection)
    # Diagnostics only. No field-specific comparison replaces the full byte check.
    for key,reason in (('source','file'),('environment','platform'),('generator','generator')):
        checks.require(encode(saved.get(key))==encode(canonical[key]),reason+'_mismatch',
                       'The recorded '+reason+' differs from the approved replay')
    checks.require(encode(cases[1])==encode(canonical['cases'][1]),'control_mismatch',
                   'Control differs from the approved example or recorded outcome')
    require(encode(canonical)==raw,'Answer does not match the selected examples and outcomes')
    checks.bind(saved)
    # A matching document is insufficient. Run every approved example on the
    # selected function from the tagged clone and compare all outcomes again.
    actual=behavior.execute(scoped,project,clone,reverse=True,checks=checks)
    reproduced=_from_execution(plan,scoped,actual,origin,observed_at,collection)
    checks.compare(encode(reproduced)==raw)
    require(checks.states['behavioral_replay']=='match','Fresh behavioral results differ from the saved answer')
    return dict(checks.summary,id=ident,project=project['id'],commit=project['commit'],
                independent_digest=checks.states['independent_digest'],
                source='match',replay='match',replayed_cases=len(target['cases']),
                status=reproduced['status'],question=reproduced['question'],
                answer=reproduced['answer'],limit=reproduced['limit'],cases=reproduced['cases'])
