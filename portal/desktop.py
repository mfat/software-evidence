"""Measure complete release AppImages in disposable, disconnected Linux desktops."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import secrets
import subprocess
from tempfile import TemporaryDirectory

from .core import BASE, OID, decode, encode, load, require, sha
from .probe_runner import actions_identity

SCHEMA = 'software-evidence/desktop/1'
PATH, PAGE = 'desktop/report.json', 'desktop/index.html'
IMAGE = 'software-evidence-desktop'
# The published asset hash is a separate pin from the related source commit.
PINS = {
    'sshpilot': dict(tag='v6.6.10',commit='82532a45b280146a6ce8b776a6fdc1264e6a3da6',
        asset='sshpilot-6.6.10-linux-x86_64.AppImage',size=128788984,
        sha256='f5186609f3f2f48abaa0d777adfcdd8360be95a9bde454589ce6b1e7ba7179d9',
        limit='The test waits for each local Bash terminal to acknowledge keyboard focus twice before typing. It does not cover input during transitions, remote login or saved credentials.',
        steps=[
            ('startup','Does the app open a usable window?',
             'The SSH Pilot window appeared and the window manager confirmed it had focus.',
             'src/sshpilot/window.py',2269),
            ('fullscreen','Can the same window enter and leave fullscreen?',
             'The first F11 set the fullscreen state. The second removed it while the window remained visible.',
             'src/sshpilot/window_fullscreen.py',269),
            ('local-shell','Does Ctrl+Shift+T open a working local terminal?',
             'A Bash process attached to a terminal received the typed command and recorded its own process ID.',
             'src/sshpilot/main.py',423),
            ('second-shell','Does the next terminal get its own shell?',
             'The second shortcut opened a distinct terminal and Bash process. That process received the next command while the first remained alive.',
             'src/sshpilot/terminal.py',4641),
            ('previous-tab','Does Ctrl+PageUp send keyboard input back to the first tab?',
             'After switching tabs, the first shell recorded the new command. Both shells remained open.',
             'src/sshpilot/window_tabs.py',2796)]),
    'flickterm': dict(tag='v0.1.16',commit='c929f518856c4e64c796c62dd1f15f86a2a18e50',
        asset='flickterm-x86_64.AppImage',size=26675704,
        sha256='b69463486adc7a455df5ea12f34c8b5410c9384a4dfbd5fbd1df8c6d4a033231',
        limit='An interactive /bin/sh reports its identity through a synthetic startup file. This session leaves plugins, remote connections and custom user shells untested.',
        steps=[
            ('startup','Does the first window show a running terminal?',
             'A visible window displayed the title sent by a live interactive shell on its own terminal.',
             'src/flick-pane.c',1164),
            ('terminal-input','Does typed input reach the visible shell?',
             'The shell recorded the typed marker with the same process ID that appeared in the window title.',
             'src/flick-pane.c',1178),
            ('new-tab','Does Ctrl+Shift+T open a separate working tab?',
             'A second process supplied a different title and recorded the new command.',
             'src/flick-window.c',1704),
            ('switch-tabs','Does keyboard input follow the selected tab in both directions?',
             'Ctrl+PageUp routed the next command to the first shell. Ctrl+PageDown returned input to the second. The recorded sequence matched exactly.',
             'src/flick-window.c',1887),
            ('close-tab','Can the first shell accept input after the second exits?',
             'Typing exit ended the second process. The first shell supplied the active title again and received a fresh command.',
             'src/flick-tab.c',163)]),
}
SHARED = ('probes/desktop.Dockerfile','probes/desktop_session.py')
PROGRAMS = (*SHARED, 'portal/desktop.py', *(f'probes/desktop_{k}.py' for k in PINS))


def pinned(projects):
    require(projects.keys()==PINS.keys() and all(p['tag']==projects[k]['tag']
            and p['commit']==projects[k]['commit'] and projects[k]['repo']=='mfat/'+k
            for k,p in PINS.items()), 'Desktop tests require the corresponding release pins')


def programs():
    return {p:sha((BASE/p).read_bytes()) for p in PROGRAMS}


def outcomes(key, result):
    """A failed or unavailable step prevents later steps from getting credit."""
    require(type(result) is dict and set(result)=={'checked','outcome','stage'} and
            type(result['stage']) is str and re.fullmatch('[a-z][a-z0-9-]{0,62}',result['stage']),
            'Bad desktop result shape')
    ids = [step[0] for step in PINS[key]['steps']]
    items, status = result['checked'],result['outcome']
    require(type(items) is list and items==ids[:len(items)] and status in ('pass','fail','error')
            and (items==ids)==(status=='pass')==(result['stage']=='complete'),
            'Unexpected desktop sequence')
    rows = ['pass']*len(items)
    if status!='pass':
        rows += [status]+['not_run']*(len(ids)-len(items)-1)
    return rows


def receipt(origin, results):
    require(results.keys()==PINS.keys(),'Missing desktop result')
    for k in PINS:
        outcomes(k, results[k])
    return dict(schema=SCHEMA,origin=dict(origin,job='desktop'),plan_sha256=sha(encode(PINS)),
                programs=programs(),assets={k:v['sha256'] for k,v in PINS.items()},results=results)


def agree(first, digest):
    require(sha(encode(first))==digest,'The two desktop runs disagreed')
    return first


def publish(files, execution, origin, projects):
    from . import desktop_page
    pinned(projects)
    require(origin['job']=='probes' and origin['repo']=='mfat/software-evidence'
            and set(origin)=={'job','repo','revision','attempt','run'} and re.fullmatch(OID,origin['revision'])
            and encode(execution)==encode(receipt(origin,execution['results'])),
            'Desktop result does not match this build')
    apps = {}
    for k,pin in PINS.items():
        driver = f'probes/desktop_{k}.py'
        cases = []
        for step,state in zip(pin['steps'],outcomes(k,execution['results'][k]),strict=True):
            ident,question,text,path,line = step
            cases.append(dict(id=ident,question=question,path=path,line=line,
                              outcome=state,observation=text if state=='pass' else None))
        apps[k] = dict({n:v for n,v in pin.items() if n!='steps'},cases=cases,
                       driver=driver,driver_sha256=execution['programs'][driver])
    report = dict(schema=SCHEMA,origin=execution['origin'],projects=apps,execution=execution,
                  jobs=['desktop','desktop-replay'])
    files[PATH] = encode(report)
    files[PAGE] = desktop_page.render(report)
    return dict(path=PATH,sha256=sha(files[PATH]),page=PAGE,page_sha256=sha(files[PAGE]))


def fetch(key, root):
    pin = PINS[key]
    path = root/pin['asset']
    url = f"https://github.com/mfat/{key}/releases/download/{pin['tag']}/{pin['asset']}"
    subprocess.run(['curl','-q','--proto','=https','--proto-redir','=https','-fsSL','--retry','2',
                    '--max-filesize',str(pin['size']),'--max-time','150','-o',str(path),url],
                   check=True,timeout=360)
    return path


def command(key, name):
    hashes = programs()
    signature = ''.join(hashes[p] for p in (*SHARED, f'probes/desktop_{key}.py'))
    pin = PINS[key]
    # Pipe the verified bytes as stdin. No volume, repository, token, real display
    # or home directory is shared with the container.
    return ['docker','run','--rm','--init','-i','--name',name,'--pull=never','--network=none',
            '--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--user=12000:12000',
            '--pids-limit=384','--memory=3g','--cpus=2','--shm-size=256m',
            '--tmpfs','/tmp:rw,exec,nosuid,nodev,mode=1777,size=1800m',
            '--tmpfs','/home/tester:rw,nosuid,nodev,uid=12000,gid=12000,mode=0700,size=256m',
            IMAGE,'start',key,str(pin['size']),pin['sha256'],sha(signature.encode())]


def exercise(key, path):
    pin = PINS[key]
    require(path.is_file() and not path.is_symlink() and path.stat().st_size==pin['size'],
            'Invalid desktop artifact')
    name = 'evidence-'+key+'-'+secrets.token_hex(8)
    with path.open('rb') as stream:
        require(hashlib.file_digest(stream,'sha256').hexdigest()==pin['sha256'],
                'AppImage hash mismatch')
        stream.seek(0)
        try:
            run = subprocess.run(command(key,name),stdin=stream,stdout=subprocess.PIPE,
                                 timeout=285,check=True)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker','rm','-f',name],stdin=subprocess.DEVNULL,timeout=20,check=False)
            raise
    require(len(run.stdout)<=1024,'Unexpected container output size')
    result = decode(run.stdout)
    outcomes(key,result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actions',action='store_true')
    parser.add_argument('--project',choices=PINS)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--appimage',type=Path)
    options.add_argument('--download',action='store_true')
    args = parser.parse_args(argv)
    pinned(load()[0]['projects'])
    if args.actions:
        job = os.environ['GITHUB_JOB']
        require(job in ('desktop','desktop-replay') and not (args.project or args.appimage or args.download),
                'Wrong desktop job')
        origin = actions_identity()
        keys = list(PINS) if job=='desktop' else list(reversed(PINS))
    else:
        if not args.project or not (args.appimage or args.download):
            parser.error('Specify --project and --download or --appimage PATH')
        keys = [args.project]
    results = {}
    for key in keys:
        with TemporaryDirectory() as temp:
            result = results[key] = exercise(key,args.appimage or fetch(key,Path(temp)))
        print(key,'verified AppImage SHA-256',PINS[key]['sha256'],flush=True)
        for step,status in zip(PINS[key]['steps'],outcomes(key,result),strict=True):
            print('Desktop',key,step[0],status,flush=True)
        if result['outcome']!='pass':
            print('::warning::Desktop check stopped for',key,'at',result['stage'],flush=True)
    if not args.actions:
        return int(results[args.project]['outcome']!='pass')
    raw = encode(receipt(origin,results))
    print('Desktop tests SHA-256',sha(raw))
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as output:
        if job=='desktop':
            output.write('report='+raw.decode())
        else:
            print('digest='+sha(raw),file=output)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
