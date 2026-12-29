"""Small, replayable answers derived from approved pairs in a release behavior plan.

Rendering never executes application code. The explicit CLI replay resolves the
target exclusively against the operator's trusted plan and checks the tag again.
"""
import json
import re
from urllib.parse import urlsplit

from . import behavior, behavior_agent, inventory_git, projects
from .core import BASE, DIGEST, decode, encode, require, sha

SCHEMA='software-evidence/answer/1'


def generator_digest():
    """Identify the Python generator even in a local build with no Git metadata."""
    files={f.name:sha(f.read_bytes()) for f in sorted((BASE/'portal').glob('*.py'))}
    return sha(encode(files))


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
    identity=dict(schema=SCHEMA,project=project['id'],repo=project['repo'],
                  tag=project['tag'],commit=project['commit'],kind=kind,
                  target={k:group[k] for k in behavior.FIELDS},examples=definition)
    return sha(encode(identity)),kind,i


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


def _record(project,group,plan_sha256,image,origin):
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
            f'--report answer-{ident}.json --id {ident}')
    generator=dict(sha256=generator_digest(),repo=origin['repo'] if origin else None,
                   revision=origin['revision'] if origin else None)
    return dict(schema=SCHEMA,id=ident,project=project,source=source,
                question=question,answer=answer,limit=limit,status=status,cases=pair,
                function_outcomes={case['id']:case['outcome'] for case in group['cases']},
                generator=generator,origin=origin,plan_sha256=plan_sha256,image=image,
                request_sha256=group['proposal']['request_sha256'],
                reply_sha256=group['proposal']['reply_sha256'],behavior_anchor=anchor,replay=replay)


def records(report):
    """Caller checks the complete behavior report against the source inventory first."""
    return [_record(report['project'],g,report['plan_sha256'],report['image'],report['origin'])
            for g in report['results'] if g['contract']==behavior_agent.CONTRACT]


def _from_execution(plan,scoped,execution,origin):
    measured=behavior.report(scoped,execution,origin)
    return _record(plan['project'],measured['results'][0],sha(encode(plan)),plan['image'],origin)


def verify(path,ident,project,plan,clone,expected=None):
    """Accept no programs, command lines, paths or case definitions from the record."""
    require(re.fullmatch(DIGEST,ident),'Expected a full answer ID')
    require(path.is_file() and path.stat().st_size<=1024**2,'Expected a small answer record')
    raw=path.read_bytes()
    require(expected is None or expected==sha(raw),'Independent answer digest mismatch')
    saved=decode(raw)
    require(encode(saved)==raw and saved.get('schema')==SCHEMA and saved.get('id')==ident,
            'Expected the original answer for this ID')
    projects.pin(project)
    behavior.validate_plan(plan,project)
    require(saved['project']==project and saved['plan_sha256']==sha(encode(plan)),
            'Answer does not match this release and approved plan')
    matches=[t for t in plan['targets'] if t['contract']==behavior_agent.CONTRACT
             and _identity(project,t)[0]==ident]
    require(len(matches)==1,'No matching answer in the approved plan')
    target=matches[0]
    scoped=dict(plan,targets=[target])
    codes={v:k for k,v in behavior.STATES.items()}
    saved_labels=saved['function_outcomes']
    states=''.join(codes[saved_labels[c['id']]] for c in target['cases'])
    previous=dict(plan_sha256=sha(encode(scoped)),states=[states])
    origin=saved['origin']
    canonical=_from_execution(plan,scoped,previous,origin)
    require(encode(canonical)==raw,'Answer does not match the selected examples and outcomes')
    if origin is not None:
        local=inventory_git._git(BASE,'rev-parse','--verify','HEAD').decode('ascii').strip()
        require(local==origin['revision'],'Use the exact generator commit named in the answer')
    # A matching document is insufficient. Run every approved example on the
    # selected function from the tagged clone and compare all outcomes again.
    actual=behavior.execute(scoped,project,clone,reverse=True)
    reproduced=_from_execution(plan,scoped,actual,origin)
    require(encode(reproduced)==raw,'Fresh behavioral results differ from the saved answer')
    return dict(id=ident,project=project['id'],commit=project['commit'],sha256=sha(raw),
                independent_digest='match' if expected else 'not_supplied',
                source='match',replay='match',replayed_cases=len(target['cases']),
                status=reproduced['status'],question=reproduced['question'],
                answer=reproduced['answer'],limit=reproduced['limit'],cases=reproduced['cases'])
