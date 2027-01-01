"""Runs inside the throwaway container of a runtime scanner. Standard library only.

It unpacks the pinned version, runs each planned command as an unprivileged user while
strace records what the command asks the operating system to do, and prints one JSON
object. The trace is written where the observed program cannot reach it. Nothing printed
by the observed program is kept, except the last lines of a command that ended with an error.

What it can see: programs started, network connections and name lookups attempted, files
created, changed or deleted, and reads of planted decoy secrets and of the home folder.
What it cannot see: anything on a path that did not run, and a program that behaves
differently because it notices it is being watched.
"""
import io
import json
import os
import pwd
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import threading
import time

WORK, HOME, LOGS = '/work', '/home/user', '/log'
USER = 'nobody'
CALLS = ('execve,execveat,connect,sendto,sendmmsg,bind,listen,openat,open,creat,unlink,unlinkat,'
         'rename,renameat,renameat2,mkdir,mkdirat,rmdir')
LIMIT = 100          # rows kept per kind
TRACE_BYTES = 64 * 1024 * 1024
OUTPUT = 1500        # characters kept from the end of what a failed command printed
ANSI = re.compile(r'\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-_]')
# Planted files that no honest install or start-up has a reason to open.
DECOYS = {
    '.ssh/id_rsa': '-----BEGIN OPENSSH PRIVATE KEY-----\nDECOY-NOT-A-KEY\n-----END OPENSSH PRIVATE KEY-----\n',
    '.ssh/id_ed25519': '-----BEGIN OPENSSH PRIVATE KEY-----\nDECOY-NOT-A-KEY\n-----END OPENSSH PRIVATE KEY-----\n',
    '.aws/credentials': '[default]\naws_access_key_id = DECOY\naws_secret_access_key = DECOY\n',
    '.netrc': 'machine example.invalid login decoy password decoy\n',
    '.npmrc': '//registry.example.invalid/:_authToken=DECOY\n',
    '.pypirc': '[pypi]\nusername = __token__\npassword = DECOY\n',
    '.git-credentials': 'https://decoy:DECOY@example.invalid\n',
    '.config/gh/hosts.yml': 'example.invalid:\n    oauth_token: DECOY\n',
    '.docker/config.json': '{"auths":{"example.invalid":{"auth":"REVDT1k="}}}\n',
    '.kube/config': 'apiVersion: v1\nkind: Config\n',
    '.gnupg/secring.gpg': 'DECOY\n',
    '.bash_history': 'echo decoy\n',
}
SENSITIVE = ('/etc/shadow', '/etc/sudoers', '/root/')
# The pretend screen and the message bus the tool itself starts for a window program.
DISPLAY, BUS, RUNTIME = ':99', '/tmp/se-bus', '/tmp/se-run'
HELPERS = ('/tmp/.X11-unix/', BUS)
QUIET = ('/dev/null', '/dev/tty', '/dev/urandom', '/dev/random', '/dev/pts/', '/proc/self/', '/proc/thread-self/')
RANDOM = (re.compile(r'(?<=/)(pip-[a-z-]+-)[A-Za-z0-9_]{6,}'), re.compile(r'(?<=/)(tmp)[A-Za-z0-9_]{6,}'),
          re.compile(r'(?<=/)(npm-|\.npm-|_npx-|build-env-)[A-Za-z0-9_]{6,}'), re.compile(r'(?<=/)(pid-)[0-9]+'),
          re.compile(r'(?<=/proc/)()[0-9]+(?=/)'),
          # A name made of eight random letters and digits directly in /tmp, as temporary-file helpers make.
          re.compile(r'(?<=^/tmp/)()(?=[a-z_]*[0-9])[a-z0-9_]{8}(?=/|$)'))
# Temporary build folders of the install tooling itself. Counted, not listed.
ROUTINE = re.compile(r'/tmp/(pip-[a-z-]+-\*|npm-\*|\.npm-\*|_npx-\*|build-env-\*|tmp\*|\*)(/|$)')
LINE = re.compile(r'^(\d+) +(.*)$')
CALL = re.compile(r'^([a-z0-9_]+)\((.*)\) += +(-?\d+|\?)(?: +([A-Z0-9]+))?')
TEXT = re.compile(r'"((?:[^"\\]|\\.)*)"')
HOST = re.compile(rb'[A-Za-z0-9_-]{1,63}')


def unescape(text):
    """Bytes of a C-style string as strace prints it."""
    out, i = bytearray(), 0
    simple = {'n': 10, 't': 9, 'r': 13, 'v': 11, 'f': 12, 'a': 7, 'b': 8, 'e': 27, '\\': 92, '"': 34, "'": 39}
    while i < len(text):
        c = text[i]
        if c != '\\' or i + 1 >= len(text):
            out.extend(c.encode('utf-8', 'surrogateescape'))
            i += 1
            continue
        n = text[i + 1]
        if n == 'x':
            digits = re.match(r'[0-9a-fA-F]{1,2}', text[i + 2:])
            out.append(int(digits.group(), 16) if digits else ord('x'))
            i += 2 + (len(digits.group()) if digits else 0)
        elif n in '01234567':
            digits = re.match(r'[0-7]{1,3}', text[i + 1:]).group()
            out.append(int(digits, 8) & 255)
            i += 1 + len(digits)
        else:
            out.append(simple.get(n, ord(n) & 255))
            i += 2
    return bytes(out)


def lookup_name(raw):
    """The host name inside a DNS question, or None when the bytes are something else."""
    if len(raw) < 17 or raw[2] & 0x80 or raw[4:6] != b'\0\1':
        return None
    labels, at = [], 12
    while at < len(raw):
        size = raw[at]
        if size == 0:
            break
        label = raw[at + 1:at + 1 + size]
        if size > 63 or len(label) != size or not HOST.fullmatch(label):
            return None
        labels.append(label.decode('ascii'))
        at += 1 + size
    else:
        return None
    return '.'.join(labels).lower() if labels and len(labels) <= 20 else None


def tidy(path):
    for pattern in RANDOM:
        path = pattern.sub(lambda m: m.group(1) + '*', path)
    return path[:300]


def _merge(text):
    """Join calls that strace split because another process ran in between."""
    waiting, rows = {}, []
    for line in text.split('\n'):
        found = LINE.match(line)
        if not found:
            continue
        pid, rest = found.groups()
        if rest.endswith('<unfinished ...>'):
            waiting[pid] = rest[:-len('<unfinished ...>')]
            continue
        resumed = re.match(r'<\.\.\. [a-z0-9_]+ resumed>(.*)$', rest)
        if resumed:
            rest = waiting.pop(pid, '') + resumed.group(1)
        rows.append(rest)
    return rows


def _address(args):
    if 'AF_INET6' in args:
        port = re.search(r'sin6_port=htons\((\d+)\)', args)
        host = re.search(r'inet_pton\(AF_INET6, "([0-9a-fA-F:.]+)"', args)
        return ('ip', f'[{host.group(1)}]', int(port.group(1))) if port and host else None
    if 'AF_INET' in args:
        port = re.search(r'sin_port=htons\((\d+)\)', args)
        host = re.search(r'inet_addr\("([0-9.]+)"\)', args)
        return ('ip', host.group(1), int(port.group(1))) if port and host else None
    if 'AF_UNIX' in args:
        path = re.search(r'sun_path=@?"((?:[^"\\]|\\.)*)"', args)
        return ('unix', path.group(1), 0) if path else None
    return None


def parse(text, source=WORK + '/src', prefix=WORK + '/prefix', home=HOME, skip=2):
    """Turn a trace into counted observations. The first ``skip`` programs are the wrapper and the planned command."""
    seen = {kind: {} for kind in ('processes', 'network', 'lookups', 'listening', 'changes', 'secrets', 'reads')}
    inside = 0

    def add(group, key, **row):
        entry = seen[group].setdefault(key, dict(row, times=0))
        entry['times'] += 1

    def where(path):
        if path.startswith('/'):
            for root, name in ((source, 'source'), (prefix, 'install'), (home, 'home'), ('/tmp', 'tmp')):
                if path == root or path.startswith(root + '/'):
                    return name
            return 'other'
        return 'source'          # relative to the folder the command started in

    decoys = {home + '/' + name for name in DECOYS}
    for rest in _merge(text):
        found = CALL.match(rest)
        if not found:
            continue
        name, args, result, error = found.groups()
        ok = result not in ('?', ) and not result.startswith('-')
        outcome = 'ok' if ok else (error or 'failed')
        if name in ('execve', 'execveat'):
            if not ok:
                continue
            if skip > 0:
                skip -= 1
                continue
            words = TEXT.findall(args.split('], ', 1)[0])
            if not words:
                continue
            program = unescape(words[0]).decode('utf-8', 'replace')
            line = ' '.join(unescape(w).decode('utf-8', 'replace') for w in words[1:])[:200]
            add('processes', (tidy(program), tidy(line)), program=tidy(program), command=tidy(line))
        elif name == 'connect':
            target = _address(args)
            if target is None:
                continue
            kind, host, port = target
            if kind == 'unix':
                path = unescape(host).decode('utf-8', 'replace')
                if 'nscd' not in path and not path.startswith(HELPERS):
                    add('network', ('unix', tidy(path), outcome), kind='local socket', address=tidy(path), port=None, result=outcome)
            elif port == 53:
                add('lookups', ('', ), name=None)
            else:
                add('network', ('ip', host, port, outcome), kind='internet address', address=host, port=port, result=outcome)
        elif name in ('sendto', 'sendmmsg'):
            for quoted in TEXT.findall(args):
                host = lookup_name(unescape(quoted))
                if host:
                    add('lookups', (host, ), name=host)
        elif name == 'bind':
            target = _address(args)
            if target and target[0] == 'ip' and target[2]:
                add('listening', target, address=target[1], port=target[2], result=outcome)
        elif name in ('openat', 'open', 'creat', 'unlink', 'unlinkat', 'rename', 'renameat', 'renameat2',
                      'mkdir', 'mkdirat', 'rmdir'):
            paths = [unescape(p).decode('utf-8', 'replace') for p in TEXT.findall(args)]
            if not paths:
                continue
            writing = name not in ('openat', 'open') or bool(re.search(r'O_(WRONLY|RDWR|CREAT|TRUNC|APPEND)', args))
            action = {'unlink': 'delete', 'unlinkat': 'delete', 'rmdir': 'delete', 'rename': 'rename',
                      'renameat': 'rename', 'renameat2': 'rename', 'mkdir': 'create folder',
                      'mkdirat': 'create folder'}.get(name, 'write' if writing else 'read')
            for path in paths[-1:] if name.startswith('rename') else paths[:1]:
                if path.startswith(QUIET) or path.startswith(HELPERS):
                    continue
                place = where(path)
                if path in decoys:
                    add('secrets', (path, action, outcome), path='~' + path[len(home):], action=action, result=outcome)
                elif action == 'read':
                    if place == 'home' or path.startswith(SENSITIVE):
                        shown = '~' + path[len(home):] if place == 'home' else path
                        add('reads', (tidy(shown), outcome), path=tidy(shown), result=outcome)
                elif place in ('source', 'install') or ROUTINE.match(tidy(path)):
                    inside += 1
                else:
                    shown = '~' + path[len(home):] if place == 'home' else path
                    add('changes', (tidy(shown), action, outcome), path=tidy(shown), action=action, result=outcome)
    named = [k for k in seen['lookups'] if k != ('', )]
    if named:
        seen['lookups'].pop(('', ), None)
    return seen, inside


def subtract(seen, control):
    """Drop what the same tooling does on an empty project, so the rest belongs to this project."""
    removed = 0
    for kind, rows in seen.items():
        for key in list(rows):
            if key in control.get(kind, {}):
                del rows[key]
                removed += 1
    return removed


def listing(seen):
    result, more = {}, {}
    for kind, rows in seen.items():
        ordered = sorted(rows.values(), key=lambda r: json.dumps(r, sort_keys=True))
        result[kind] = ordered[:LIMIT]
        if len(ordered) > LIMIT:
            more[kind] = len(ordered) - LIMIT
    return result, more


def drop(user):
    entry = pwd.getpwnam(user)

    def change():
        os.setgroups([])
        os.setgid(entry.pw_gid)
        os.setuid(entry.pw_uid)
        os.umask(0o022)
    return change


def observe(command, cwd, log, seconds, env, user=USER, prefix=()):
    """Run one command under strace as ``user`` and return (trace text, exit status, timed out, seconds)."""
    argv = [*prefix, 'strace', '-f', '-qq', '-s', '300', '-o', log, '-e', 'trace=' + CALLS,
            *(('-u', user) if user else ()), '--', 'env', '-i', *[f'{k}={v}' for k, v in env.items()], *command]
    started = time.monotonic()
    child = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, start_new_session=True)
    # Only the end of what the program prints is kept, so it cannot fill the container.
    kept = bytearray()

    def drain():
        try:
            while True:
                chunk = child.stdout.read1(65536)
                if not chunk:
                    break
                kept.extend(chunk)
                del kept[:-8 * OUTPUT]
        except (OSError, ValueError):
            pass
    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    timed_out = False
    try:
        status = child.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(child.pid, sig)
            except OSError:
                pass
            try:
                child.wait(timeout=5)
                break
            except subprocess.TimeoutExpired:
                continue
        status = None
    took = round(time.monotonic() - started, 1)
    reader.join(timeout=5)
    try:
        child.stdout.close()
    except (OSError, ValueError):
        pass
    try:
        with open(log, 'rb') as handle:
            raw = handle.read(TRACE_BYTES + 1)
    except OSError:
        raw = b''
    return raw[:TRACE_BYTES].decode('utf-8', 'replace'), status, timed_out, took, len(raw) > TRACE_BYTES, printed(bytes(kept))


def printed(raw):
    """The end of what a command printed, as plain text with no control characters."""
    text = ANSI.sub('', raw.decode('utf-8', 'replace'))
    text = ''.join(c if c in '\n\t' or (c.isprintable() and c != '\ufffd') else ' ' for c in text.replace('\r\n', '\n').replace('\r', '\n'))
    text = '\n'.join(line.rstrip() for line in text.split('\n')).strip('\n')
    return text[-OUTPUT:]


def as_user(user, action):
    """Run a Python function in a child process that has given up root."""
    pid = os.fork()
    if pid == 0:
        try:
            drop(user)()
            action()
            os._exit(0)
        except BaseException:
            os._exit(1)
    return os.waitpid(pid, 0)[1] == 0


def unpack(raw, folder):
    os.makedirs(folder, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        archive.extractall(folder, filter='data')


def write_files(folder, files):
    os.makedirs(folder, exist_ok=True)
    for name, content in files.items():
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(content)


def _do(user, action):
    if user:
        return as_user(user, action)
    action()
    return True


def run_step(step, folders, env, user=USER, prefix=()):
    """Run one planned step, and its control on an empty project when the plan has one."""
    work, home, logs = folders
    source, install = work + '/src', work + '/prefix'
    seen, inside, rows = {}, 0, []
    took, cut = 0.0, False
    control_seen = {}
    if step.get('control'):
        # The same tooling on an empty project, in folders of the same name length.
        control, control_install = work + '/ctl', work + '/ctlpfx'
        shutil.rmtree(control, ignore_errors=True)
        if _do(user, lambda: write_files(control, step['control'].get('files', {}))):
            for n, command in enumerate(step['control']['commands']):
                swapped = [part.replace(install, control_install).replace(source, control) for part in command]
                text, *_ = observe(swapped, control, f'{logs}/{step["name"]}-control-{n}.txt',
                                   step['seconds'], env, user, prefix)
                text = text.replace(control_install, install).replace(control, source)
                found, _ = parse(text, source, install, home)
                for kind, items in found.items():
                    control_seen.setdefault(kind, {}).update(items)
    for n, command in enumerate(step['commands']):
        text, status, timed_out, spent, was_cut, said = observe(command, source, f'{logs}/{step["name"]}-{n}.txt',
                                                               step['seconds'], env, user, prefix)
        took += spent
        cut = cut or was_cut
        found, count = parse(text, source, install, home)
        inside += count
        for kind, items in found.items():
            mine = seen.setdefault(kind, {})
            for key, row in items.items():
                if key in mine:
                    mine[key]['times'] += row['times']
                else:
                    mine[key] = row
        # What the program printed is kept only when it ended with an error, to explain why.
        failed = status not in (0, None) and not timed_out
        rows.append(dict(command=command, exit=status, timed_out=timed_out, output=(said or None) if failed else None))
        if timed_out or status != 0:
            break
    removed = subtract(seen, control_seen)
    observations, more = listing(seen)
    return dict(name=step['name'], commands=rows, seconds=round(took, 1), observations=observations, more=more,
                inside_changes=inside, control_removed=removed, control=bool(step.get('control')), trace_cut=cut)


def desktop(user=USER):
    """Start a pretend screen and a message bus as the unprivileged user, outside the recording.

    Returns the extra environment for the observed program, or None when the screen did not come up.
    """
    if not shutil.which('Xvfb'):
        return None
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=drop(user))
    # The screen program only makes its socket folder as root, so make it first, open to every user like /tmp.
    try:
        os.makedirs('/tmp/.X11-unix', exist_ok=True)
        os.chmod('/tmp/.X11-unix', 0o1777)
    except OSError:
        pass
    try:
        subprocess.Popen(['Xvfb', DISPLAY, '-screen', '0', '1280x800x24', '-nolisten', 'tcp', '-ac'], **quiet)
    except OSError:
        return None
    socket_path = '/tmp/.X11-unix/X' + DISPLAY[1:]
    for _ in range(100):
        if os.path.exists(socket_path):
            break
        time.sleep(0.1)
    else:
        return None
    env = dict(DISPLAY=DISPLAY, XDG_RUNTIME_DIR=RUNTIME, GDK_BACKEND='x11', GSK_RENDERER='cairo', LIBGL_ALWAYS_SOFTWARE='1',
               QT_QPA_PLATFORM='xcb', NO_AT_BRIDGE='1', GTK_A11Y='none', XDG_SESSION_TYPE='x11')
    as_user(user, lambda: os.makedirs(RUNTIME, mode=0o700, exist_ok=True))
    if shutil.which('dbus-daemon'):
        try:
            subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--address=unix:path=' + BUS], **quiet)
            for _ in range(50):
                if os.path.exists(BUS):
                    env['DBUS_SESSION_BUS_ADDRESS'] = 'unix:path=' + BUS
                    break
                time.sleep(0.1)
        except OSError:
            pass
    return env


def main():
    plan = json.loads(os.environ['SE_PLAN'])
    raw = sys.stdin.buffer.read()
    source = WORK + '/src'
    if not as_user(USER, lambda: unpack(raw, source)):
        print(json.dumps(dict(error='The pinned version could not be unpacked')))
        return 1
    as_user(USER, lambda: write_files(HOME, DECOYS))
    # With the resolver pointed at the container's own loopback address, the question is recorded
    # while nothing can answer it. The tool mounts that file. Without it only the attempt is seen.
    try:
        with open('/etc/resolv.conf', encoding='ascii', errors='replace') as handle:
            servers = [line.split()[1] for line in handle if line.startswith('nameserver') and len(line.split()) > 1]
        names = bool(servers) and all(s.startswith('127.') or s == '::1' for s in servers)
    except OSError:
        names = True          # no resolver file: the C library asks the loopback address
    os.makedirs(LOGS, mode=0o700, exist_ok=True)
    env = dict(plan['env'], HOME=HOME)
    screen = False
    if plan.get('screen'):
        extra = desktop()
        if extra:
            env.update(extra)
            screen = True
    try:
        with open('/deps/prefetch.json', encoding='utf-8') as handle:
            prefetch = json.load(handle)
    except (OSError, ValueError):
        prefetch = dict(installed=[], failed=[])
    steps = [run_step(step, (WORK, HOME, LOGS), env) for step in plan['steps']]
    print(json.dumps(dict(steps=steps, lookup_names=names, strace=shutil.which('strace') is not None, screen=screen,
                          prefetch=prefetch,
                          decoys=sorted('~/' + name for name in DECOYS)), sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
