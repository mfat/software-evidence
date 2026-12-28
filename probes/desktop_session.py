"""Private Debian desktop. Only the container entry point consumes the pinned AppImage."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
HOME = Path('/home/tester')
APP = Path('/tmp/release.AppImage')
RUN = Path('/tmp/squashfs-root/AppRun')
NULL = subprocess.DEVNULL


def need(value):
    if not value:
        raise ValueError('invalid-session')


class Desktop:
    def __init__(self, cases):
        self.cases = cases
        self.checked = []
        self.app = None
        self.label = 'window-manager'

    def cmd(self, *argv):
        return subprocess.run(argv, check=True, text=True, errors='replace', timeout=8,
                              stdin=NULL, stderr=NULL, stdout=subprocess.PIPE).stdout.strip()

    def start(self, *argv, env=None):
        need(self.app is None)
        self.label = 'launch'
        child = dict(os.environ, APPIMAGE=str(APP), OWD=str(HOME), ARGV0=str(APP))
        child.update(env or {})
        self.app = subprocess.Popen([str(RUN), *argv],cwd=HOME,env=child,stdin=NULL,
                                    stdout=NULL,stderr=NULL,start_new_session=True)
        return self.app

    def wait(self, predicate, label='condition', timeout=25):
        self.label = label
        deadline = time.monotonic()+timeout
        while time.monotonic()<deadline:
            if self.app is not None and self.app.poll() is not None:
                self.label = 'app-exited'
                raise RuntimeError
            value = predicate()
            if value:
                return value
            time.sleep(.08)
        raise TimeoutError

    def windows(self):
        clients = self.cmd('xprop','-root','_NET_CLIENT_LIST_STACKING')
        found = []
        for wid in reversed(re.findall(r'0x[0-9a-fA-F]+',clients)):
            try:
                if 'IsViewable' in self.cmd('xwininfo','-id',wid):
                    found.append(int(wid,16))
            except subprocess.CalledProcessError:
                continue  # A transient window may have closed during enumeration.
        return found

    def title(self, wid):
        try:
            return self.cmd('xdotool','getwindowname',str(wid))
        except subprocess.CalledProcessError:
            return ''

    def focus(self, wid):
        self.label = 'activate'
        self.cmd('xdotool','windowactivate','--sync',str(wid))
        self.wait(lambda: self.cmd('xdotool','getactivewindow')==str(wid),'check-focus')

    def key(self, chord):
        self.cmd('xdotool','key','--clearmodifiers','--delay','70',chord)

    def type(self, text):
        self.cmd('xdotool','type','--clearmodifiers','--delay','35',text)

    def passed(self, ident):
        need(self.cases[len(self.checked)]==ident and self.app is not None and self.app.poll() is None)
        self.checked.append(ident)


def drive(key):
    # Isolated Python intentionally excludes the working directory from sys.path.
    sys.path.insert(0,str(HERE))
    if key=='sshpilot':
        import desktop_sshpilot as driver
    else:
        import desktop_flickterm as driver
    ui = Desktop(driver.CASES)
    manager = subprocess.Popen(['openbox','--sm-disable'],stdin=NULL,stdout=NULL,stderr=NULL)
    try:
        ui.wait(lambda:'window id #' in ui.cmd('xprop','-root','_NET_SUPPORTING_WM_CHECK'),
                'window-manager')
        ui.cmd('setxkbmap','us')
        driver.run(ui)
        need(tuple(ui.checked)==driver.CASES)
        outcome = 'pass'
    except (TimeoutError,AssertionError):
        outcome = 'fail'
    except Exception:
        outcome = 'error'
    finally:
        # Teardown is mandatory even on an early exit. Docker removes the full
        # PID namespace, including detached terminals, when the entry point ends.
        for child in (ui.app, manager):
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
    label = ui.label if outcome!='pass' else 'complete'
    need(re.fullmatch('[a-z][a-z0-9-]{0,62}',label))
    print(json.dumps(dict(checked=ui.checked,outcome=outcome,stage=label)),flush=True)


def start(key, size, digest, binding):
    need(os.getuid()==12000 and Path.home()==HOME and Path.cwd()==Path('/tmp'))
    # Reject a stale local Docker image, even if the asset itself matches.
    programs = ('desktop.Dockerfile','desktop_session.py','desktop_'+key+'.py')
    signature = ''.join(hashlib.sha256((HERE/p).read_bytes()).hexdigest() for p in programs)
    need(hashlib.sha256(signature.encode()).hexdigest()==binding)
    with APP.open('xb') as handle:
        handle.write(sys.stdin.buffer.read(int(size)+1))
    with APP.open('rb') as handle:
        need(APP.stat().st_size==int(size) and hashlib.file_digest(handle,'sha256').hexdigest()==digest)
    APP.chmod(0o700)
    for name, sub in (('RUNTIME','run'), ('CONFIG','.config'), ('CACHE','.cache'),
                      ('DATA','.local/share'), ('STATE','.local/state')):
        folder = HOME/sub
        folder.mkdir(mode=0o700,parents=True)
        os.environ['XDG_'+('RUNTIME_DIR' if name=='RUNTIME' else name+'_HOME')]=str(folder)
    os.environ.update(GDK_BACKEND='x11',GSK_RENDERER='cairo',LIBGL_ALWAYS_SOFTWARE='1',
                      XDG_SESSION_TYPE='x11',GTK_A11Y='none',GSETTINGS_BACKEND='memory',
                      NO_AT_BRIDGE='1',GIO_USE_VFS='local')
    subprocess.run([str(APP),'--appimage-extract'],check=True,timeout=60,
                   stdin=NULL,stdout=NULL,stderr=NULL)
    need(RUN.is_file())
    subprocess.run(['xvfb-run','-a','-s','-screen 0 1440x960x24 -nolisten tcp',
                    'dbus-run-session','--',sys.executable,'-I','-B',str(HERE/'desktop_session.py'),
                    'drive',key],check=True,timeout=200,stdin=NULL,stderr=NULL)


if __name__=='__main__':
    need(sys.argv[2] in ('sshpilot','flickterm'))
    if sys.argv[1]=='drive':
        drive(sys.argv[2])
    elif sys.argv[1]=='start':
        start(*sys.argv[2:])
    else:
        raise SystemExit(2)
