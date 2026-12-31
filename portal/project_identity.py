"""Common identity of portable records and per-invocation verification states."""
from datetime import datetime, timezone
import json
import os
import platform
import re
import subprocess
import sys

from . import inventory_git
from .core import BASE, DATA, PROJECT, OID, encode, require, sha

SCANNER = 'software-evidence/scanner/1'
COMPILER_FILES=('compiler/analyze.cjs','compiler/package-lock.json','compiler/package.json')
SCAN_FILES = (*COMPILER_FILES,'review_typescript.py','inventory_git.py','projects.py','project_scan.py','language_adapters.py','review_ecma.py','py_inventory.py','review_cst.py',
              'py_facts.py','c_inventory.py','c_facts.py')


def collection_name(registry, plans):
    """Advertise only a conventional, trusted pair of checkout-relative paths."""
    root = registry.resolve().parent
    if (root.parent == DATA and re.fullmatch(PROJECT, root.name)
            and registry.resolve() == root / 'projects' and plans.resolve() == root / 'behavior'):
        return root.name
    return None


def replay_options(name, *, behavior=False):
    if name is None:
        return ''
    require(isinstance(name, str) and re.fullmatch(PROJECT, name), 'Invalid collection name')
    return f' --registry data/{name}/projects' + (f' --plans data/{name}/behavior' if behavior else '')


def _digest(names):
    return sha(encode({name:sha((BASE/'portal'/name).read_bytes()) for name in names}))


def generator_digest():
    return _digest([*COMPILER_FILES, *(f.name for f in (BASE/'portal').glob('*.py'))])


def validate_origin(where):
    if where is None:
        return
    from .projects import _repo
    require(type(where) is dict and set(where)=={'repo','revision','run','attempt'}
            and isinstance(where['revision'],str) and re.fullmatch(OID,where['revision'])
            and all(type(where[k]) is int and 0<where[k]<10**18 for k in ('run','attempt')),
            'Invalid workflow origin')
    _repo(where['repo'])


def origin():
    env=os.environ
    require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_EVENT_NAME') in
            ('push','schedule','workflow_dispatch','workflow_run') and
            env.get('GITHUB_REF','').startswith('refs/heads/'), 'Unexpected workflow event')
    where=dict(repo=env['GITHUB_REPOSITORY'],revision=env['GITHUB_SHA'],
               run=int(env['GITHUB_RUN_ID']),attempt=int(env['GITHUB_RUN_ATTEMPT']))
    validate_origin(where)
    return where


def checkout():
    return inventory_git._git(BASE,'rev-parse','--verify','HEAD').decode('ascii').strip()


def check_revision(where):
    if where is not None:
        require(checkout()==where['revision'],'Use the exact generator commit named in the record')


def source_environment():
    return dict(platform=sys.platform+'/'+platform.machine().lower(),
                python=f'{sys.version_info.major}.{sys.version_info.minor}')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def timestamp(value):
    require(isinstance(value,str) and len(value)==25 and
            datetime.fromisoformat(value).astimezone(timezone.utc).isoformat(timespec='seconds')==value,
            'Expected an observation time in UTC with whole seconds')
    return value


def verdicts(expectation):
    require(expectation in ('not_applicable','supported','failed','error'),'Invalid expectation')
    return dict(internal_consistency='match',independent_digest='not_supplied',source_replay='not_run',
                behavioral_replay='not_applicable' if expectation=='not_applicable' else 'not_run',
                expectation=expectation)


def metadata(origin,observed_at,*,image=None,expectation='not_applicable',environment=None):
    validate_origin(origin)
    if image is None:
        if environment is None:
            environment=source_environment()
        require(type(environment) is dict and set(environment)=={'python','platform'}
                and re.fullmatch(r'[a-z0-9_.-]{1,32}/[a-z0-9_.-]{1,32}',environment['platform'])
                and re.fullmatch(r'[0-9]{1,2}\.[0-9]{1,2}',environment['python']),
                'Invalid source environment')
    else:
        from . import behavior_container as worker
        environment=dict(platform=worker.PLATFORM,image=image,python=worker.PYTHON)
    generator=dict(sha256=generator_digest(),repo=origin['repo'] if origin else None,
                   revision=origin['revision'] if origin else None)
    return dict(generator=generator,origin=origin,observed_at=timestamp(observed_at),
                scanner=dict(version=SCANNER,sha256=_digest(SCAN_FILES)),
                environment=environment,verification=verdicts(expectation))


class Verification:
    """Update only the checks actually performed, including on a stopped replay."""
    def __init__(self,behavioral,expected=None,publication=None):
        self.expected=expected
        self.publication=publication
        self.states=verdicts('not_applicable')
        self.states.update(internal_consistency='not_run',
                           independent_digest='not_run' if expected is not None else 'not_supplied')
        if behavioral:
            self.states.update(behavioral_replay='not_run',expectation='unavailable')
        self.summary=dict(verification=self.states,
                          publication_check='not_run' if publication is not None else 'not_supplied')
        self.reason,self.error='file_unavailable','Cannot read this record'

    def require(self,condition,reason,message):
        if not condition:
            self.reason,self.error=reason,message
            raise ValueError(message)

    def digest(self,raw):
        self.summary['sha256']=sha(raw)
        if self.expected is not None:
            self.reason,self.error='digest_mismatch','Independent file digest mismatch'
            self.states['independent_digest']='mismatch'
            require(self.expected==self.summary['sha256'],self.error)
            self.states['independent_digest']='match'
        self.reason,self.error='record_mismatch','Check record format, generator files, project and plan'
        self.states['internal_consistency']='mismatch'

    def bind(self,record,*,registry=None):
        """Record structural agreement before consulting any local Git repository."""
        self.states.update(internal_consistency='match',expectation=record['verification']['expectation'])
        if registry is not None:
            self.error='Report does not match the selected project registration'
            self.summary['registry']='mismatch'
            require(record['project']==registry,self.error)
            self.summary['registry']='match'
        where=record['origin']
        if self.publication is not None:
            self.reason,self.error='publication_mismatch','Wrong publisher, workflow run or attempt'
            self.summary['publication_check']='mismatch'
            require(where and self.publication==f"{where['repo']}@{where['run']}.{where['attempt']}",self.error)
            self.summary['publication_check']='match'
        # Only include record metadata after the requested identity checks agree.
        self.summary.update(pin=record['project'],**{k:record[k] for k in (
            'schema','origin','observed_at','generator','scanner','environment','scope',
            'plan_schema','plan_sha256') if k in record})
        self.states['source_replay']='unavailable'
        self.reason,self.error='generator_mismatch','Use the exact generator commit named in the record'
        check_revision(where)
        if 'plan_schema' not in record:
            self.summary['local_environment']=source_environment()
            self.error='Use the recorded OS, architecture and Python version for source replay'
            require(self.summary['local_environment']==record['environment'],self.error)
        self.reason,self.error='source_unavailable','Cannot reproduce the selected source from the tagged clone'

    def source_match(self):
        self.states.update(source_replay='match',behavioral_replay='unavailable')
        self.reason,self.error='replay_unavailable','Isolated execution unavailable or incomplete'

    def compare(self,agrees):
        self.states.update(source_replay='match',behavioral_replay='match' if agrees else 'mismatch')
        self.reason,self.error='replay_mismatch','Local results differ from the report'


def verify_cli(args,callback,*,behavioral):
    checks=Verification(behavioral,args.expected,args.publication)
    try:
        result=callback(args,checks)
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,RecursionError,
            subprocess.SubprocessError):
        # Never echo arbitrary exception messages, input values or local paths from a bad record.
        result=dict(checks.summary,error=checks.error)
        code=1
    else:
        result=dict(checks.summary,**result)
        code=0
    if args.operation=='verify-answer':
        result['reason']=checks.reason if code else 'match'
        if args.html is not None:
            from . import replay_receipt
            try:
                content=replay_receipt.render(result)
                with args.html.open('xb') as dest:
                    dest.write(content)
            except OSError:
                result['receipt_error']='Cannot create the receipt. Choose a new writable HTML path.'
                code=1
    print(json.dumps(result,indent=2))
    return code
