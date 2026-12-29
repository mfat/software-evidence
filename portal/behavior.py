"""Opt-in behavioral tests for exact, explicitly selected Python release functions."""
import ast
import os
from pathlib import Path
import re
import warnings

from . import behavior_cases as templates, behavior_container as sandbox, behavior_extract as extract
from . import projects, inventory_git, behavior_agent as agent, project_identity as identity
from .project_identity import origin
from .core import BASE, DIGEST, OID, decode, encode, read, require, sha

SCHEMA='software-evidence/behavior/2'
PLAN='software-evidence/behavior-plan/1'
RECEIPT='software-evidence/behavior-run/2'
STATES={'P':'pass','F':'fail','E':'error'}
FIELDS=agent.FIELDS
LIMIT=32


def programs():
    return {'portal/'+name:sha((BASE/'portal'/name).read_bytes())
            for name in ('behavior.py','behavior_agent.py','behavior_container.py',*sandbox.MODULES)}


def _suggest(fn):
    """Only propose a family. Recognition is never permission to execute."""
    attrs={n.attr for n in ast.walk(fn) if isinstance(n,ast.Attribute)}
    words={n.value.lower() for n in ast.walk(fn)
           if isinstance(n,ast.Constant) and type(n.value) is str and len(n.value)<96}
    args=fn.args.posonlyargs+fn.args.args
    if len(args)==2 and ('create_connection' in attrs or '127.0.0.1' in words):
        return 'connection-ready'
    if len(args)!=1:
        return None
    if 'sub' in attrs and re.search('redact|scrub|mask|sanit|censor|hide',fn.name,re.I):
        return 'redact-text'
    if 'startswith' in attrs and {'http://','https://'}<=words:
        return 'web-address'
    if 'hostname' in attrs and 'scheme' in attrs and {'password','username'} & attrs:
        return 'public-url-error'
    if 'hostname' in attrs and ('is_loopback' in attrs or 'localhost' in words):
        return 'loopback-url'
    return None


def signature(path,blob,source,name,contract):
    require((contract in templates.CONTRACTS or contract==agent.CONTRACT) and len(source)<=1024**2, 'Unsupported contract or file size')
    unit=extract.select(source,name,contract)
    span=b'\n'.join(source.split(b'\n')[unit.line-1:unit.end])
    return dict(path=path,blob=blob,sha256=sha(source),function=name,contract=contract,
                line=unit.line,end=unit.end,dependencies=unit.dependencies,span_sha256=sha(span))


def _binding(t):
    data={k:t[k] for k in FIELDS}
    if t['contract']==agent.CONTRACT:
        data['proposal']=t['proposal']
    return data


def _case_plan(project,target):
    key=target['contract']
    if key==agent.CONTRACT:
        return agent.expand(project,target)
    return dict(target,**templates.CONTRACTS[key],cases=templates.cases(key))


def _plan(project,targets):
    return dict(schema=PLAN,project=project,image=sandbox.IMAGE,programs=programs(),
                targets=[_case_plan(project,t) for t in targets])


def _select(project,entries,only=None,*,paired=False):
    """Inspect pinned bytes without importing, compiling or calling application functions."""
    projects.pin(project)
    requested=set(only or [])
    found=set()
    targets=[]
    for path,blob,source,skip in entries:
        if skip or not path.endswith('.py') or len(source)>1024**2:
            continue
        if requested and not any(label.rpartition(':')[0]==path for label in requested):
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                tree=ast.parse(source.decode('utf-8-sig'),filename='<candidate>')
                eligible=set(extract.candidate_names(tree,agent.CONTRACT)) if paired and not requested else None
        except (ValueError,UnicodeError,RecursionError,SyntaxError,OverflowError):
            continue
        for node in tree.body:
            if not isinstance(node,ast.FunctionDef):
                continue
            if eligible is not None and node.name not in eligible:
                continue
            label=path+':'+node.name
            if requested and label not in requested:
                continue
            contract=agent.CONTRACT if paired else _suggest(node)
            if contract:
                try:
                    target=signature(path,blob,source,node.name,contract)
                except (ValueError,SyntaxError,RecursionError,OverflowError):
                    continue
                targets.append(target)
                found.add(label)
                if not paired:
                    require(len(targets)<=LIMIT,'Too many candidates. Limit discovery with --only PATH:FUNCTION.')
    require(found>=requested,'Requested function missing or unsupported')
    return sorted(targets,key=lambda t:(t['path'],t['function']))


def candidates(project,entries,only=None):
    return _select(project,entries,only,paired=True)


def chosen(project,entries,label):
    targets=candidates(project,entries,[label])
    require(len(targets)==1,'Expected a single supported release function')
    return targets[0]


def discover(project,entries,only=None,*,drafts=(),examples_only=False):
    """Adopt only explicitly supplied drafts after checking the release again."""
    require(not (examples_only and only),'Cannot select built-in templates with --examples-only')
    adopted=[agent.reviewed(project,doc) for doc in drafts]
    require(len(adopted)<=LIMIT,'Too many proposals')
    if adopted:
        entries=list(entries)
    targets=[] if examples_only else _select(project,entries,only)
    for binding in adopted:
        label=binding['path']+':'+binding['function']
        candidate=chosen(project,entries,label)
        candidate['proposal']=binding['proposal']
        require(encode(candidate)==encode(binding),'Draft does not match release bytes')
        targets.append(candidate)
    require(targets,'No compatible functions found. No tests were generated.')
    targets.sort(key=lambda t:(t['path'],t['function']))
    return validate_plan(_plan(project,targets),project)


def validate_plan(plan,p):
    projects.pin(p)
    require(type(plan) is dict and plan.get('schema')==PLAN and type(plan.get('targets')) is list
            and 0<len(plan['targets'])<=LIMIT,
            'Missing or oversized test plan')
    targets=[]
    previous=None
    for t in plan['targets']:
        path,name=t['path'],t['function']
        require(isinstance(path,str) and path.isprintable() and path.endswith('.py') and
                '\\' not in path and not any(part in ('','.','..') for part in path.split('/'))
                and projects._include(path,p['roots']) and isinstance(name,str) and name.isidentifier()
                and (t['contract'] in templates.CONTRACTS or t['contract']==agent.CONTRACT) and re.fullmatch(OID,t['blob'])
                and all(re.fullmatch(DIGEST,t[k]) for k in ('sha256','span_sha256'))
                and type(t['line']) is type(t['end']) is int and 0<t['line']<=t['end']
                and type(t['dependencies']) is list and all(isinstance(dep,str) and dep.isprintable()
                                                             for dep in t['dependencies']),
                'Unexpected function binding')
        require(previous is None or (path,name)>previous,'Duplicate or out-of-order function')
        previous=path,name
        targets.append(_binding(t))
    require(encode(plan)==encode(_plan(p,targets)), 'Plan differs from the registered release or generator')
    return plan


def release_files(p,local=None,paths=None):
    """The execution route fetches only the configured release, never a branch or an agent selection."""
    with projects.release_repository(p,local) as root:
        roots=sorted(paths) if paths else ([] if p['roots']==['.'] else p['roots'])
        def accepts(path):
            return path.endswith('.py') and projects._include(path,p['roots']) and (not paths or path in paths)
        yield from inventory_git.selected_files(root,p['commit'],roots,accepts)


def approved_sources(plan,p,entries):
    validate_plan(plan,p)
    sources={path:(blob,data) for path,blob,data,skip in entries if not skip}
    for t in plan['targets']:
        require(t['path'] in sources,'Missing or skipped approved file')
        blob,source=sources[t['path']]
        target=signature(t['path'],blob,source,t['function'],t['contract'])
        if target['contract']==agent.CONTRACT:
            target['proposal']=t['proposal']
        require(encode(_case_plan(p,target))==encode(t),'Release bytes or selected function changed')
    return {t['path']:sources[t['path']][1] for t in plan['targets']}


def execute(plan,p,local=None,reverse=False,*,checks=None):
    validate_plan(plan,p)
    paths={t['path'] for t in plan['targets']}
    sources=approved_sources(plan,p,release_files(p,local,paths))
    if checks is not None:
        checks.source_match()
    image=sandbox.build(plan['programs'])
    targets=plan['targets']
    codes={value:k for k,value in STATES.items()}
    states=[]
    for t in reversed(targets) if reverse else targets:
        signature_only={k:t[k] for k in FIELDS}
        if t['contract']==agent.CONTRACT:
            signature_only['pairs']=t['proposal']['pairs']
        raw=sandbox.run(image,signature_only,sources[t['path']],reverse)
        ids=[case['id'] for case in t['cases']]
        require(type(raw) is dict and set(raw)==set(ids) and all(v in codes for v in raw.values()),
                'Incomplete worker results')
        states.append(''.join(codes[raw[k]] for k in ids))
    if reverse:
        states.reverse()
    return dict(plan_sha256=sha(encode(plan)),states=states)


def report(plan,execution,where=None,*,observed_at=None):
    validate_plan(plan,plan['project'])
    if observed_at is None:
        observed_at=identity.now()
    require(set(execution)=={'plan_sha256','states'} and execution['plan_sha256']==sha(encode(plan))
            and type(execution['states']) is list,'Results are from a different test plan')
    results=[]
    for target,codes in zip(plan['targets'],execution['states'],strict=True):
        require(type(codes) is str and all(code in STATES for code in codes),'Invalid outcome')
        cases=[dict(case,outcome=STATES[code]) for case,code in zip(target['cases'],codes,strict=True)]
        results.append(dict(target,cases=cases))
    rows=[c for group in results for c in group['cases']]
    counts={state:sum(c['outcome']==state for c in rows) for state in STATES.values()}
    counts.update(functions=len(results),cases=len(rows),controls=sum(c['control'] for c in rows))
    status='error' if counts['error'] else 'failed' if counts['fail'] else 'supported'
    return dict(schema=SCHEMA,project=plan['project'],plan_schema=PLAN,plan_sha256=execution['plan_sha256'],
                programs=plan['programs'],image=plan['image'],results=results,counts=counts,
                **identity.metadata(where,observed_at,image=plan['image'],expectation=status))


def unpack(data,source=None,plan=None):
    """Reconstruct every case and count. This checks structure, not execution."""
    if plan is None:
        bindings=[_binding(t) for t in data['results']]
        plan=_plan(data['project'],bindings)
    if source is not None:
        require(source['project']==plan['project'],'Test belongs to another project')
        files={f['path']:f for f in source['release']['files']}
        for t in plan['targets']:
            f=files[t['path']]
            require(f['skip'] is None and (f['sha256'],f['blob'])==(t['sha256'],t['blob']),
                    'Behavior target differs from the source report')
    codes={v:k for k,v in STATES.items()}
    states=[''.join(codes[c['outcome']] for c in t['cases']) for t in data['results']]
    result=dict(plan_sha256=data['plan_sha256'],states=states)
    observed_at=identity.timestamp(data['observed_at'])
    require(encode(report(plan,result,data['origin'],observed_at=observed_at))==encode(data),
            'Changed test results or definitions')
    return result


def plans(pins,directory):
    directory=Path(directory)
    require(not directory.is_symlink() and directory.is_dir(),'Missing behavior plan directory')
    records={}
    for path in sorted(directory.glob('*.json')):
        require(path.is_file() and not path.is_symlink() and path.stem in pins and
                path.stat().st_size<=1024**2, 'Unexpected behavior plan')
        key=path.stem
        records[key]=validate_plan(read(path),pins[key])
    require(records,'No approved test plans')
    return records


def receipt(records,where,reverse=False):
    items={}
    for key in sorted(records,reverse=reverse):
        plan=records[key]
        execution=items[key]=execute(plan,plan['project'],reverse=reverse)
        measured=report(plan,execution,where)
        for group in measured['results']:
            print('Behavior',key,group['contract'],sha(encode([group['path'],group['function']]))[:16],
                  ' '.join(c['id']+'='+c['outcome'] for c in group['cases']),flush=True)
        print('Behavior counts',key,measured['counts'],flush=True)
        if measured['counts']['error'] or measured['counts']['fail']:
            print('::warning::A behavioral check failed or could not run for',key)
    return dict(schema=RECEIPT,origin=where,generator_sha256=identity.generator_digest(),projects=items)


def agreed(records,where,raw,digest,*,observed_at=None):
    require(sha(raw)==digest,'Independent behavior runs disagreed')
    data=decode(raw)
    require(encode(data)==raw and set(data)=={'schema','origin','generator_sha256','projects'}
            and data['generator_sha256']==identity.generator_digest() and data['schema']==RECEIPT
            and encode(data['origin'])==encode(where) and data['projects'].keys()==records.keys(),
            'Wrong behavioral test receipt or workflow attempt')
    return {k:report(plan,data['projects'][k],where,observed_at=observed_at) for k,plan in records.items()}


def hosted(pins,directory):
    # Actions consumes the line delimiter of a single-line GITHUB_OUTPUT value.
    # The primary job timestamps its envelope. Both jobs hash identical inner results.
    raw=os.environ['BEHAVIOR_TESTS'].encode()+b'\n'
    envelope=decode(raw)
    require(encode(envelope)==raw and set(envelope)=={'observed_at','receipt'},
            'Behavior outputs disagreed with the canonical envelope')
    return agreed(plans(pins,directory),origin(),encode(envelope['receipt']),os.environ['BEHAVIOR_REPLAY'],
                  observed_at=identity.timestamp(envelope['observed_at']))
