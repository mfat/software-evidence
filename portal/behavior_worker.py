"""Container entry point. One pinned source file in, result labels out."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys


def _spec(target):
    return target['pairs'] if target['contract']=='paired-examples' else target['contract']


def execute(packet, extract, templates, case_id):
    """Only used by a disposable case process. Never import an application module."""
    target = packet['target']
    raw = base64.b64decode(packet['source'],validate=True)
    if hashlib.sha256(raw).hexdigest()!=target['sha256']:
        raise ValueError('Unexpected source')
    unit=extract.select(raw,target['function'],target['contract'])
    if (unit.line,unit.end,unit.dependencies)!=(target['line'],target['end'],target['dependencies']):
        raise ValueError('Unexpected function')
    with open(os.devnull,'w') as null,redirect_stdout(null),redirect_stderr(null):
        value=templates.run(_spec(target),unit.load(),case_id)
    if value not in ('pass','fail','error'):
        raise ValueError('Unexpected result')
    return value


def main():
    if os.getuid()!=65534 or sys.version_info[:2]!=(3,12) or not sys.flags.isolated:
        raise ValueError('Wrong worker environment')
    sys.path.insert(0,str(Path(__file__).parent))
    import behavior_extract as extract
    raw=sys.stdin.buffer.read(2*1024*1024)
    packet=json.loads(raw)
    target=packet['target']
    if target['contract']=='paired-examples':
        import behavior_vectors as templates
    else:
        import behavior_cases as templates
    ids=[row['id'] for row in templates.cases(_spec(target))]
    if len(sys.argv)>1:
        if len(sys.argv)!=2 or sys.argv[1] not in ids:
            raise ValueError('Unexpected case')
        resource.setrlimit(resource.RLIMIT_CPU,(2,3))
        resource.setrlimit(resource.RLIMIT_AS,(192*1024**2,)*2)
        result=execute(packet,extract,templates,sys.argv[1])
        print(result,flush=True)
        return
    output={}
    for case_id in reversed(ids) if packet['reverse'] else ids:
        try:
            child=subprocess.run([sys.executable,'-I','-B','-S',__file__,case_id],
                                 input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=4)
            states={b'pass\n':'pass',b'fail\n':'fail',b'error\n':'error'}
            state=states.get(child.stdout,'error') if child.returncode==0 else 'error'
        except subprocess.TimeoutExpired:
            state='error'
        output[case_id]=state
    print(json.dumps(output,sort_keys=True),flush=True)


if __name__=='__main__':
    main()
