"""Transport only the trusted worker and verified bytes. No host paths or tokens."""
import base64
from io import BytesIO
from pathlib import Path
import re
import secrets
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from .core import BASE,decode,encode,require,sha

PLATFORM='linux/amd64'
PYTHON='3.12'
IMAGE=f'python:{PYTHON}-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd'
MODULES=('behavior_extract.py','behavior_cases.py','behavior_vectors.py','behavior_worker.py')
RECIPE=f'''FROM {IMAGE}
COPY *.py /worker/
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python3","-I","-B","-S","/worker/behavior_worker.py"]
'''


def context(programs):
    data=BytesIO()
    with tarfile.open(fileobj=data,mode='w') as archive:
        for name in ('Dockerfile',*MODULES):
            if name=='Dockerfile':
                raw=RECIPE.encode('ascii')
            else:
                path='portal/'+name
                raw=(BASE/path).read_bytes()
                require(sha(raw)==programs[path],'Worker changed after planning')
            info=tarfile.TarInfo(name)
            info.size=len(raw)
            info.mode=0o444
            archive.addfile(info,BytesIO(raw))
    return data.getvalue()


def build(programs):
    with TemporaryDirectory() as tmp:
        image_id=Path(tmp)/'image'
        subprocess.run(['docker','build','--platform='+PLATFORM,'--network=none',
                        '--iidfile',str(image_id),'-'],input=context(programs),check=True,timeout=240,
                       stdout=subprocess.DEVNULL)
        image=image_id.read_text('ascii').strip()
    require(re.fullmatch('sha256:[a-f0-9]{64}',image),'Missing built image identity')
    return image


def run(image,target,source,reverse):
    require(re.fullmatch('sha256:[a-f0-9]{64}',image),'Unexpected worker image ID')
    require(sha(source)==target['sha256'] and len(source)<=1024**2,
            'Source outside the approved file pin or limit')
    packet=encode(dict(target=target,source=base64.b64encode(source).decode('ascii'),reverse=reverse))
    name='behavior-'+secrets.token_hex(10)
    cmd=['docker','run','--name',name,'--rm','--init','-i','--pull=never','--platform='+PLATFORM,
         '--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
         '--user=65534:65534','--pids-limit=16','--memory=320m','--cpus=1',
         '--ulimit','core=0:0','--tmpfs','/tmp:rw,noexec,nosuid,nodev,mode=1777,size=8m',image]
    try:
        result=subprocess.run(cmd,input=packet,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              check=True,timeout=75)
    except subprocess.TimeoutExpired:
        subprocess.run(['docker','rm','-f',name],stdin=subprocess.DEVNULL,timeout=15,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
        raise
    require(0<len(result.stdout)<=4096,'Unexpected worker response length')
    return decode(result.stdout)
