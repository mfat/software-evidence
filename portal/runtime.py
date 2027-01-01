"""Runtime scanners run the pinned version and record what it does.

This is the only place where the tool runs code from the project it reviews. It does so
in a throwaway container with the network cut off, no host folders, no credentials and an
unprivileged user, and only when the operator asks for it with ``qa runtime``.

Two runtime scanners are built in:

- ``install`` runs the project's own install step (Python build, Node lifecycle scripts).
- ``launch`` starts the program for a short time.

The plan is made on the trusted side from Git objects read as data. Nothing in the project
chooses the container, its limits or the recorder.
"""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib

from . import inventory_git, project_identity, tool
from .core import BASE, require, sha

SCHEMA = 'software-evidence/runtime-report/1'
NAMES = ('install', 'launch')
ABOUT = {
    'install': 'Runs the project’s own install step and records what it does.',
    'launch': 'Starts the program for a short time and records what it does.',
}
ENGINES = ('docker', 'podman')
BASE_IMAGE = 'python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd'
BACKENDS = ('setuptools', 'wheel', 'hatchling', 'flit-core', 'poetry-core', 'pdm-backend', 'setuptools-scm', 'uv-build')
# Dependencies that mean the program opens a window, and the ones the desktop part of the image already provides.
WINDOW = frozenset(('pygobject', 'pycairo', 'pyqt5', 'pyqt6', 'pyside2', 'pyside6', 'wxpython', 'kivy', 'pygame',
                    'pyglet', 'customtkinter', 'dearpygui'))
PROVIDED = frozenset(('pygobject', 'pycairo'))
DESKTOP_CORE = ('xvfb', 'dbus', 'gcc', 'libc6-dev', 'pkg-config', 'libcairo2-dev', 'libffi-dev', 'libglib2.0-dev',
                'adwaita-icon-theme', 'fonts-dejavu-core')
# Installed one by one: a name this Debian release lacks is skipped and the rest still installs.
DESKTOP_EXTRA = ('libgirepository-2.0-dev', 'libgirepository1.0-dev', 'gir1.2-gtk-4.0', 'gir1.2-adw-1', 'gir1.2-gtk-3.0',
                 'gir1.2-vte-3.91', 'gir1.2-vte-2.91', 'gir1.2-gtksource-5', 'gir1.2-secret-1', 'gir1.2-notify-0.7',
                 'libgl1', 'libegl1', 'libgl1-mesa-dri', 'libxkbcommon-x11-0', 'libxcb-cursor0', 'libxcb-icccm4',
                 'libxcb-image0', 'libxcb-keysyms1', 'libxcb-randr0', 'libxcb-render-util0', 'libxcb-shape0',
                 'libxcb-xinerama0', 'libxcb-xfixes0', 'libdbus-1-3', 'libfontconfig1')
# Installs each declared dependency on its own, as a ready-made wheel only, and notes which ones worked.
PREFETCH = ('import json,subprocess,sys;done=dict(installed=[],failed=[])\n'
            'for d in sys.argv[1:]:\n'
            ' ok=subprocess.run([sys.executable,"-m","pip","install","--no-cache-dir","--disable-pip-version-check",'
            '"--only-binary=:all:","--prefix","/deps",d]).returncode==0\n'
            ' done["installed" if ok else "failed"].append(d)\n'
            'json.dump(done,open("/deps/prefetch.json","w"))')
# The same toolkits on an empty window: what every window program does, to subtract from what this one does.
WINDOW_CONTROL = '''
try:
    import gi
    gi.require_version('Gtk', '4.0')
    from gi.repository import Gtk, GLib
    app = Gtk.Application(application_id='org.example.Control')
    def show(a):
        Gtk.ApplicationWindow(application=a).present()
        GLib.timeout_add(1500, a.quit)
    app.connect('activate', show)
    app.run(None)
except Exception:
    pass
try:
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QWidget
    q = QApplication([])
    w = QWidget()
    w.show()
    QTimer.singleShot(1500, q.quit)
    q.exec()
except Exception:
    pass
'''
SITE = 'lib/python3.12/site-packages'
ENV = {
    'PATH': '/work/prefix/bin:/usr/local/bin:/usr/bin:/bin',
    'PYTHONPATH': f'/work/prefix/{SITE}:/deps/{SITE}',
    'LANG': 'C.UTF-8', 'CI': '1', 'PIP_DISABLE_PIP_VERSION_CHECK': '1', 'PIP_NO_INPUT': '1',
    'PYTHONDONTWRITEBYTECODE': '1', 'npm_config_update_notifier': 'false', 'npm_config_fund': 'false',
    'npm_config_audit': 'false', 'npm_config_offline': 'true',
}
PIP = ['python3', '-m', 'pip', 'install', '--no-index', '--no-deps', '--no-build-isolation', '--no-cache-dir',
       '--prefix', '/work/prefix', '.']
NODE_SCRIPTS = ('preinstall', 'install', 'postinstall', 'prepare')
REQUIREMENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,80}(\[[A-Za-z0-9,._-]{1,80}\])?'
                         r'( ?(==|>=|<=|~=|!=|<|>) ?[A-Za-z0-9.*+!_-]{1,40}( ?, ?(==|>=|<=|~=|!=|<|>) ?[A-Za-z0-9.*+!_-]{1,40}){0,4})?')
SCRIPT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,60}')
RELATIVE = re.compile(r'(\./)?[A-Za-z0-9_][A-Za-z0-9._/-]{0,200}')
KINDS = ('processes', 'network', 'lookups', 'listening', 'changes', 'secrets', 'reads')
NO_SCREEN = 'No screen was provided. A program that opens a window stops early, and what would follow was not seen.'
WITH_SCREEN = ('A pretend screen was provided so a window could open. Nobody clicked or typed anything. Only what the '
               'program does by itself after starting was seen.')
LIMITS = (
    'Only what happened on this one run is listed. Code on a path that did not run was not seen.',
    'The internet was cut off. A connection that was attempted is listed as attempted. What the program would '
    'have sent or fetched is unknown.',
    'A program can notice that it is being watched and behave differently.',
    'Dependencies were not installed from the project’s own instructions. A step that needs a part that is '
    'not in the container stops early, and what would follow was not seen.',
)
CONTROL_PYPROJECT = ('[build-system]\nrequires = ["setuptools"]\nbuild-backend = "setuptools.build_meta"\n\n'
                     '[project]\nname = "empty-control"\nversion = "0"\n')


@dataclass(frozen=True)
class Settings:
    use: tuple = NAMES               # which runtime scanners run
    engine: str | None = None        # docker or podman. None picks the first one installed
    launch: tuple = ()               # the operator's own start command, instead of the detected one
    install_seconds: int = 300
    launch_seconds: int = 20
    prefetch: bool = True            # put declared Python dependencies into the image as ready-made wheels
    screen: bool | None = None       # a pretend screen for window programs. None decides from the dependencies


def settings(section):
    """Read the ``[runtime_scanners]`` section of the operator's settings file."""
    allowed = {'use', 'engine', 'launch', 'install_seconds', 'launch_seconds', 'prefetch', 'screen'}
    require(isinstance(section, dict) and set(section) <= allowed,
            'The runtime_scanners section takes: ' + ', '.join(sorted(allowed)))
    use = section.get('use', list(NAMES))
    require(isinstance(use, list) and all(n in NAMES for n in use) and len(set(use)) == len(use),
            'Known runtime scanners: ' + ', '.join(NAMES))
    engine = section.get('engine')
    require(engine is None or engine in ENGINES, 'engine is docker or podman')
    launch = section.get('launch', [])
    require(isinstance(launch, list) and len(launch) <= 20 and all(
        isinstance(x, str) and x and x.isprintable() and len(x) <= 300 for x in launch), 'launch is a command as a list of texts')
    times = {}
    for key, default, top in (('install_seconds', 300, 1800), ('launch_seconds', 20, 600)):
        value = section.get(key, default)
        require(type(value) is int and 5 <= value <= top, f'{key} is a number of seconds from 5 to {top}')
        times[key] = value
    prefetch = section.get('prefetch', True)
    require(type(prefetch) is bool, 'prefetch is true or false')
    screen = section.get('screen')
    require(screen is None or type(screen) is bool, 'screen is true or false')
    return Settings(tuple(n for n in NAMES if n in use), engine, tuple(launch), prefetch=prefetch, screen=screen, **times)


def _file(root, commit, name, limit=1024 * 1024):
    """One top-level file of the pinned version, as data. None when it is absent or too large."""
    try:
        raw = inventory_git._git(Path(root), 'show', f'{commit}:{name}')
    except ValueError:
        return None
    return raw if len(raw) <= limit else None


def _toml(raw):
    try:
        data = tomllib.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _json(raw):
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _table(data, *keys):
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data if isinstance(data, dict) else {}


RUNNERS = ('node', 'bash', 'sh', 'python3')


def _runner(root, commit, name):
    """The interpreter for a declared program file: the one its first line names, from a fixed list."""
    raw = _file(root, commit, name[2:] if name.startswith('./') else name)
    if raw is None:
        return None
    first = raw.split(b'\n', 1)[0].decode('utf-8', 'replace')
    if first.startswith('#!'):
        words = first[2:].replace('/', ' ').split()
        for word in reversed(words):
            if word in RUNNERS:
                return word
            if word == 'python':
                return 'python3'
        return None
    return 'node' if name.endswith(('.js', '.cjs', '.mjs')) else None


def _name(requirement):
    found = re.match(r'[A-Za-z0-9][A-Za-z0-9._-]*', requirement.strip())
    return re.sub(r'[-_.]+', '-', found.group()).lower() if found else None


def dependencies(pyproject, requirements):
    """Declared Python dependencies that are a plain name and version. Everything else is skipped and counted.

    Also returns the name of every declared dependency, plain or not, to tell a window program.
    """
    rows = []
    listed = pyproject.get('project', {}).get('dependencies') if isinstance(pyproject.get('project'), dict) else None
    if isinstance(listed, list):
        rows.extend(x for x in listed if isinstance(x, str))
    if requirements:
        for line in requirements.decode('utf-8', 'replace').split('\n'):
            line = line.split('#', 1)[0].strip()
            if line and not line.startswith('-'):
                rows.append(line)
            elif line:
                rows.append('')          # a pip option: counted as skipped, never passed on
    kept, skipped = [], 0
    for row in rows[:200]:
        row = row.strip()
        if REQUIREMENT.fullmatch(row) and row not in kept and len(kept) < 60:
            kept.append(row)
        else:
            skipped += 1
    names = {n for n in map(_name, rows[:200]) if n}
    return kept, skipped + max(0, len(rows) - 200), names


def plan(root, commit, chosen=Settings()):
    """Decide what each runtime scanner runs. Returns (steps for the worker, rows for the report, dependencies)."""
    pyproject_raw, setup = _file(root, commit, 'pyproject.toml'), _file(root, commit, 'setup.py')
    package_raw = _file(root, commit, 'package.json')
    pyproject = _toml(pyproject_raw) if pyproject_raw else {}
    package = _json(package_raw) if package_raw else {}
    python = pyproject_raw is not None or setup is not None
    steps, rows = [], []

    def off(name):
        rows.append(dict(name=name, enabled=False, state='off', reason='Switched off for this run.'))

    def nothing(name, reason):
        rows.append(dict(name=name, enabled=True, state='nothing_to_run', reason=reason))

    if 'install' not in chosen.use:
        off('install')
    else:
        commands, control = [], dict(files={}, commands=[])
        if python:
            commands.append(PIP)
            control['files']['pyproject.toml'] = CONTROL_PYPROJECT
            control['commands'].append(PIP)
        scripts = _table(package, 'scripts')
        present = [s for s in NODE_SCRIPTS if isinstance(scripts.get(s), str)]
        if present:
            commands.extend(['npm', 'run', s] for s in present)
            control['files']['package.json'] = json.dumps(dict(name='empty-control', version='0.0.0',
                                                               scripts={s: 'true' for s in present}))
            control['commands'].extend(['npm', 'run', s] for s in present)
        if commands:
            steps.append(dict(name='install', seconds=chosen.install_seconds, commands=commands, control=control))
        else:
            nothing('install', 'This version has no Python build and no Node install script at its top level.')
    if 'launch' not in chosen.use:
        off('launch')
    else:
        command, control, origin = None, None, None
        if chosen.launch:
            command, origin = list(chosen.launch), 'chosen by the operator'
        else:
            # A window program first, then the command named like the project, then the first one declared.
            title = _table(pyproject, 'project').get('name')
            title = re.sub(r'[-_.]+', '-', title).lower() if isinstance(title, str) else None
            for table in ('gui-scripts', 'scripts'):
                names = sorted(n for n in _table(pyproject, 'project', table) if isinstance(n, str) and SCRIPT.fullmatch(n))
                if names:
                    same = [n for n in names if re.sub(r'[-_.]+', '-', n).lower() == title]
                    pick = (same or names)[0]
                    why = ('the window program the project declares' if table == 'gui-scripts' else
                           'the command named like the project' if same else 'the first command the project declares')
                    command, origin = ['/work/prefix/bin/' + pick], f'{why} ({pick})'
                    control = dict(files={}, commands=[['python3', '-c', 'pass']])
                    break
        if command is None and package:
            entry = package.get('bin')
            if isinstance(entry, dict) and entry:
                entry = entry[sorted(entry)[0]]
            runner = _runner(root, commit, entry) if isinstance(entry, str) and RELATIVE.fullmatch(entry) and '..' not in entry else None
            if runner:
                command, origin = [runner, entry], 'the program the project declares in package.json'
                control = dict(files={}, commands=[['node', '-e', '0']] if runner == 'node' else [[runner, '-c', 'true']])
            elif isinstance(_table(package, 'scripts').get('start'), str):
                command, origin = ['npm', 'run', 'start'], 'the start script in package.json'
                control = dict(files={'package.json': json.dumps(dict(name='empty-control', version='0.0.0',
                                                                    scripts=dict(start='true')))},
                               commands=[['npm', 'run', 'start']])
        if command:
            step = dict(name='launch', seconds=chosen.launch_seconds, commands=[command], origin=origin)
            if control:
                step['control'] = control
            steps.append(step)
        else:
            nothing('launch', 'No start command was found. Set launch in the runtime_scanners section of evidence.toml.')
    wanted, skipped, names = dependencies(pyproject, _file(root, commit, 'requirements.txt')) if python else ([], 0, set())
    launch = next((step for step in steps if step['name'] == 'launch'), None)
    screen = launch is not None and (chosen.screen if chosen.screen is not None else bool(
        names & WINDOW or _table(pyproject, 'project', 'gui-scripts')))
    if screen:
        # The window toolkits come with the desktop part of the image. The control is an empty window.
        wanted = [w for w in wanted if _name(w) not in PROVIDED]
        if launch['commands'][0][0] != 'node' and launch['commands'][0][:2] != ['npm', 'run']:
            launch['control'] = dict(files={'se_control.py': WINDOW_CONTROL}, commands=[['python3', 'se_control.py']])
    if not chosen.prefetch:
        wanted, skipped = [], 0
    return steps, rows, dict(wanted=wanted, skipped=skipped, screen=screen)


def engine(name=None):
    """The container program to use. Runtime scanners never run without one."""
    for candidate in ((name, ) if name else ENGINES):
        if shutil.which(candidate):
            return candidate
    raise ValueError('Runtime scanners need Docker or Podman. Neither was found, so nothing was run.')


def recipe(wanted=(), desktop=False):
    lines = [f'FROM {BASE_IMAGE}',
             'RUN apt-get update && apt-get install -y --no-install-recommends strace nodejs npm '
             '&& rm -rf /var/lib/apt/lists/*',
             'RUN ' + json.dumps(['python3', '-m', 'pip', 'install', '--no-cache-dir', '--disable-pip-version-check', *BACKENDS]),
             'RUN mkdir -p /work /home/user /log /deps /worker']
    if desktop:
        # A pretend screen, a message bus and the GTK and Qt system parts, for programs that open a window.
        lines.append('RUN apt-get update && apt-get install -y --no-install-recommends ' + ' '.join(DESKTOP_CORE)
                     + ' && for p in ' + ' '.join(DESKTOP_EXTRA)
                     + '; do apt-get install -y --no-install-recommends "$p" || echo "not available: $p"; done'
                     ' && rm -rf /var/lib/apt/lists/*')
        lines.append('RUN python3 -m pip install --no-cache-dir --disable-pip-version-check pycairo PyGObject'
                     ' || python3 -m pip install --no-cache-dir --disable-pip-version-check pycairo "PyGObject<3.51"'
                     ' || echo "PyGObject could not be built"')
    if wanted:
        # Ready-made wheels only, so no code from a dependency runs while the image is built.
        lines.append('RUN ' + json.dumps(['python3', '-c', PREFETCH, *wanted]))
    lines += ['COPY runtime_worker.py /worker/runtime_worker.py',
              'ENTRYPOINT ["python3","-I","-B","-S","/worker/runtime_worker.py"]', '']
    return '\n'.join(lines)


def build(program, wanted=(), desktop=False):
    """Build the container image from trusted inputs only. Returns its ID."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / 'context'
        folder.mkdir()
        (folder / 'Dockerfile').write_text(recipe(wanted, desktop), 'ascii')
        shutil.copyfile(BASE / 'portal' / 'runtime_worker.py', folder / 'runtime_worker.py')
        mark = Path(tmp) / 'image'
        done = subprocess.run([program, 'build', '--iidfile', str(mark), str(folder)], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=2400)
        if done.returncode:
            raise ValueError('The container image could not be built: ' + done.stderr.decode('utf-8', 'replace')[-400:])
        image = mark.read_text('ascii').strip()
    image = image if image.startswith('sha256:') else 'sha256:' + image
    require(re.fullmatch('sha256:[a-f0-9]{64}', image), 'Missing built image identity')
    return image


RESOLVER = 'nameserver 127.0.0.1\noptions timeout:1 attempts:1\n'


def command(program, image, packet, resolver):
    """The exact container command. Every limit here is set by the tool, never by the project.

    The only thing shared with this computer is one read-only file the tool wrote itself. It points
    name lookups at the container's own loopback address, so the name asked for can be recorded
    while nothing can answer.
    """
    return [program, 'run', '--rm', '-i', '--pull=never', '--network=none', '--read-only',
            '-v', f'{resolver}:/etc/resolv.conf:ro',
            '--cap-drop=ALL', '--cap-add=SETUID', '--cap-add=SETGID', '--cap-add=SYS_PTRACE', '--cap-add=KILL',
            '--security-opt=no-new-privileges', '--pids-limit=512', '--memory=2g', '--cpus=2', '--ulimit', 'core=0:0',
            '--tmpfs', '/work:rw,exec,nosuid,nodev,mode=1777,size=1g',
            '--tmpfs', '/home/user:rw,nosuid,nodev,mode=1777,size=64m',
            '--tmpfs', '/tmp:rw,exec,nosuid,nodev,mode=1777,size=512m',
            '--tmpfs', '/log:rw,noexec,nosuid,nodev,mode=0700,size=256m',
            '-e', 'SE_PLAN=' + packet, image]


def _version(program):
    try:
        out = subprocess.run([program, '--version'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=20).stdout.decode('utf-8', 'replace')
    except (OSError, subprocess.SubprocessError):
        return 'unknown'
    return ' '.join(out.split())[:80] or 'unknown'


def run(req, root, chosen=Settings()):
    """Run the chosen runtime scanners on the pinned version and return the report."""
    root = Path(root)
    commit = req['commit']
    inventory_git._commit(root, commit)
    steps, rows, deps = plan(root, commit, chosen)
    report = dict(schema=SCHEMA, repo=req['repo'], tag=req['tag'], commit=commit, request_sha256=req['request_sha256'],
                  tool=dict(tool.current()), observed_at=project_identity.now(), network='blocked',
                  engine=None, image=None, decoys=[], lookup_names=False, screen=False, limits=list(LIMITS))
    if steps:
        program = engine(chosen.engine)
        image = build(program, deps['wanted'], deps['screen'])
        archive = inventory_git._git(root, 'archive', '--format=tar', commit)
        require(len(archive) <= 512 * 1024 * 1024, 'This version is too large for a runtime scanner')
        packet = json.dumps(dict(env=ENV, screen=deps['screen'], steps=[{k: v for k, v in s.items() if k != 'origin'} for s in steps]),
                            separators=(',', ':'))
        limit = sum(s['seconds'] * (len(s['commands']) + len(s.get('control', {}).get('commands', ()))) for s in steps) + 120
        with tempfile.TemporaryDirectory() as tmp:
            os.chmod(tmp, 0o755)
            resolver = Path(tmp) / 'resolv.conf'
            resolver.write_text(RESOLVER, 'ascii')
            os.chmod(resolver, 0o644)
            try:
                done = subprocess.run(command(program, image, packet, resolver), input=archive, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, timeout=limit)
            except subprocess.TimeoutExpired:
                raise ValueError('The container did not finish in time and was stopped') from None
        require(done.returncode == 0 and 0 < len(done.stdout) <= 8 * 1024 * 1024,
                'The container failed: ' + done.stderr.decode('utf-8', 'replace')[-400:])
        result = json.loads(done.stdout)
        require(isinstance(result, dict) and 'steps' in result, 'The container failed: ' + str(result.get('error'))[:200])
        origins = {s['name']: s.get('origin') for s in steps}
        for step in result['steps']:
            rows.append(dict(name=step['name'], enabled=True, state='ran', reason=None, origin=origins.get(step['name']),
                             commands=step['commands'], seconds=step['seconds'], observations=step['observations'],
                             more=step['more'], inside_changes=step['inside_changes'], control=step['control'],
                             control_removed=step['control_removed'], trace_cut=step['trace_cut']))
        fetched = result.get('prefetch') if isinstance(result.get('prefetch'), dict) else {}
        screen = bool(result.get('screen'))
        report.update(engine=dict(name=program, version=_version(program)),
                      image=dict(base=BASE_IMAGE, id=image, recipe_sha256=sha(recipe(deps['wanted'], deps['screen']).encode()),
                                 desktop=deps['screen'],
                                 prefetched=[str(x)[:200] for x in fetched.get('installed', [])][:60],
                                 prefetch_failed=[str(x)[:200] for x in fetched.get('failed', [])][:60],
                                 prefetch_skipped=deps['skipped']),
                      decoys=result.get('decoys', []), lookup_names=bool(result.get('lookup_names')), screen=screen,
                      limits=[*LIMITS, WITH_SCREEN if screen else NO_SCREEN])
    report['scanners'] = sorted(rows, key=lambda r: NAMES.index(r['name']))
    return validate(report)


def _text(value, size):
    return isinstance(value, str) and len(value) <= size and '\0' not in value


def validate(report):
    """Accept only a well-formed runtime report. A published one is untrusted input."""
    keys = {'schema', 'repo', 'tag', 'commit', 'request_sha256', 'tool', 'observed_at', 'network', 'engine', 'image',
            'decoys', 'lookup_names', 'screen', 'limits', 'scanners'}
    require(type(report) is dict and set(report) == keys and report['schema'] == SCHEMA, 'Not a runtime report')
    require(_text(report['repo'], 200) and _text(report['commit'], 40) and _text(report['request_sha256'], 64)
            and (report['tag'] is None or _text(report['tag'], 128)) and report['network'] == 'blocked'
            and _text(report['observed_at'], 40) and type(report['lookup_names']) is bool
            and type(report['screen']) is bool, 'Malformed runtime report')
    require(report['tool'] is None or tool.valid(report['tool']), 'Malformed runtime report')
    require(type(report['decoys']) is list and len(report['decoys']) <= 40 and all(_text(x, 100) for x in report['decoys'])
            and type(report['limits']) is list and len(report['limits']) <= 10 and all(_text(x, 400) for x in report['limits']),
            'Malformed runtime report')
    if report['engine'] is not None:
        require(type(report['engine']) is dict and set(report['engine']) == {'name', 'version'}
                and report['engine']['name'] in ENGINES and _text(report['engine']['version'], 80), 'Malformed runtime report')
        image = report['image']
        require(type(image) is dict and set(image) == {'base', 'id', 'recipe_sha256', 'desktop', 'prefetched', 'prefetch_failed',
                                                       'prefetch_skipped'}
                and _text(image['base'], 200) and isinstance(image['id'], str) and re.fullmatch('sha256:[a-f0-9]{64}', image['id'])
                and type(image['desktop']) is bool and all(
                    type(image[k]) is list and len(image[k]) <= 60 and all(_text(x, 200) for x in image[k])
                    for k in ('prefetched', 'prefetch_failed'))
                and type(image['prefetch_skipped']) is int, 'Malformed runtime report')
    rows = report['scanners']
    require(type(rows) is list and [r.get('name') if type(r) is dict else None for r in rows] == list(NAMES),
            'A runtime report lists every runtime scanner once')
    for row in rows:
        require(type(row['enabled']) is bool and row.get('state') in ('ran', 'off', 'nothing_to_run')
                and (row['state'] != 'off') == row['enabled'], 'Malformed runtime scanner row')
        if row['state'] != 'ran':
            require(set(row) == {'name', 'enabled', 'state', 'reason'} and _text(row['reason'], 300), 'Malformed runtime scanner row')
            continue
        require(set(row) == {'name', 'enabled', 'state', 'reason', 'origin', 'commands', 'seconds', 'observations', 'more',
                             'inside_changes', 'control', 'control_removed', 'trace_cut'}
                and report['engine'] is not None and row['reason'] is None
                and (row['origin'] is None or _text(row['origin'], 200))
                and type(row['commands']) is list and 0 < len(row['commands']) <= 12
                and isinstance(row['seconds'], (int, float)) and type(row['inside_changes']) is int
                and type(row['control']) is bool and type(row['control_removed']) is int and type(row['trace_cut']) is bool,
                'Malformed runtime scanner row')
        for item in row['commands']:
            require(type(item) is dict and set(item) == {'command', 'exit', 'timed_out', 'output'}
                    and (item['output'] is None or _text(item['output'], 2000)) and type(item['command']) is list
                    and 0 < len(item['command']) <= 30 and all(_text(x, 400) for x in item['command'])
                    and (item['exit'] is None or type(item['exit']) is int) and type(item['timed_out']) is bool,
                    'Malformed runtime command')
        seen = row['observations']
        require(type(seen) is dict and set(seen) == set(KINDS) and type(row['more']) is dict
                and set(row['more']) <= set(KINDS) and all(type(v) is int for v in row['more'].values()),
                'Malformed runtime observations')
        for kind in KINDS:
            require(type(seen[kind]) is list and len(seen[kind]) <= 100, 'Malformed runtime observations')
            for item in seen[kind]:
                require(type(item) is dict and len(item) <= 6 and type(item.get('times')) is int and all(
                    value is None or type(value) is int or _text(value, 400) for value in item.values()),
                        'Malformed runtime observation')
    return report


def bind(report, req):
    """A runtime report may be shown with a review only when it observed exactly that version."""
    validate(report)
    require(report['repo'] == req['repo'] and report['commit'] == req['commit']
            and report['request_sha256'] == req['request_sha256'], 'The runtime report is for a different version or request')
    return report


def brief(report):
    """The short form carried by lists: which runtime scanners ran and how much each saw."""
    rows = []
    for row in report['scanners']:
        item = dict(name=row['name'], enabled=row['enabled'], state=row['state'])
        if row['state'] == 'ran':
            item['observations'] = {kind: len(row['observations'][kind]) + row['more'].get(kind, 0) for kind in KINDS}
        rows.append(item)
    return rows
