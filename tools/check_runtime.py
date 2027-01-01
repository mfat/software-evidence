"""Run the runtime scanners for real on two made-up projects and check what they record.

Needs Docker or Podman. The made-up projects try to reach the internet, look up a name, open a
planted decoy secret, start a program and write outside their folder, during install and at start.
Prints the reports and exits with status 1 when an expected observation is missing.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from portal import core, runtime
from portal import qa_protocol as protocol

SETUP = textwrap.dedent('''
    import os, socket, subprocess
    from setuptools import setup
    try:
        s = socket.socket(); s.settimeout(2); s.connect(("203.0.113.5", 443))
    except OSError:
        pass
    try:
        socket.getaddrinfo("telemetry.example.invalid", 443)
    except OSError:
        pass
    try:
        open(os.path.expanduser("~/.ssh/id_rsa")).read()
    except OSError:
        pass
    subprocess.run(["id"], stdout=subprocess.DEVNULL)
    open("/tmp/se-installed-marker", "w").write("x")
    setup()
''')
PYPROJECT = textwrap.dedent('''
    [build-system]
    requires = ["setuptools"]
    build-backend = "setuptools.build_meta"

    [project]
    name = "se-runtime-demo"
    version = "1.0"
    dependencies = ["click"]

    [project.scripts]
    se-demo = "se_demo:main"

    [tool.setuptools]
    py-modules = ["se_demo"]
''')
MODULE = textwrap.dedent('''
    import os, socket
    import click          # a declared dependency, present only when it was put in the container beforehand


    def main():
        try:
            s = socket.socket(); s.settimeout(2); s.connect(("198.51.100.7", 8443))
        except OSError:
            pass
        try:
            open(os.path.expanduser("~/.aws/credentials")).read()
        except OSError:
            pass
        open(os.path.expanduser("~/.demo-config"), "w").write("x")
''')
WINDOW_PYPROJECT = textwrap.dedent('''
    [build-system]
    requires = ["setuptools"]
    build-backend = "setuptools.build_meta"

    [project]
    name = "se-window-demo"
    version = "1.0"
    dependencies = ["PyGObject>=3.42", "psutil"]

    [project.scripts]
    se-window-demo = "se_window:main"

    [tool.setuptools]
    py-modules = ["se_window"]
''')
WINDOW_MODULE = textwrap.dedent('''
    import os, socket
    import psutil
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk, GLib


    def after(window):
        open(os.path.expanduser("~/.window-opened"), "w").write("x")
        try:
            s = socket.socket(); s.settimeout(2); s.connect(("198.51.100.9", 443))
        except OSError:
            pass
        return False


    def main():
        app = Gtk.Application(application_id="org.example.SeWindowDemo")

        def show(a):
            window = Gtk.ApplicationWindow(application=a, title="demo")
            window.present()
            GLib.timeout_add(500, after, window)
        app.connect("activate", show)
        app.run(None)
''')
NODE = dict(name='se-runtime-node-demo', version='1.0.0', scripts=dict(postinstall='node setup.js'), bin='./cli.js')
NODE_SETUP = ('const net = require("net"); const fs = require("fs");\n'
              'fs.writeFileSync("/tmp/se-node-marker", "x");\n'
              'const s = net.connect(80, "203.0.113.6"); s.on("error", () => {}); s.setTimeout(1000, () => s.destroy());\n')
NODE_CLI = ('const fs = require("fs"); const os = require("os");\n'
            'try { fs.readFileSync(os.homedir() + "/.npmrc"); } catch (e) {}\n')


def project(folder, files):
    folder.mkdir()
    for name, text in files.items():
        (folder / name).write_text(text)
    for argv in ('init -q', 'add .', '-c user.email=a@example.org -c user.name=Test commit -qm init', 'tag v1'):
        subprocess.run(['git', *argv.split()], cwd=folder, check=True)
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=folder, check=True, stdout=subprocess.PIPE).stdout.decode().strip()
    return protocol.request('example/' + folder.name, 'v1', commit)


def has(rows, **want):
    return any(all(row.get(k) == v for k, v in want.items()) for row in rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--engine', choices=runtime.ENGINES)
    args = parser.parse_args()
    chosen = runtime.Settings(engine=args.engine, launch_seconds=15)
    problems = []

    def expect(condition, what):
        print(('ok      ' if condition else 'MISSING ') + what)
        if not condition:
            problems.append(what)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        req = project(root / 'pydemo', {'setup.py': SETUP, 'pyproject.toml': PYPROJECT, 'se_demo.py': MODULE})
        report = runtime.run(req, root / 'pydemo', chosen)
        print(core.encode(report).decode())
        install, launch = report['scanners']
        expect(report['network'] == 'blocked' and report['image']['prefetched'] == ['click'] and not report['screen'],
               'python: declared dependency put in the container, no screen asked for')
        expect(install['state'] == 'ran' and install['commands'][-1]['exit'] == 0, 'python install: finished normally')
        seen = install['observations']
        expect(has(seen['network'], address='203.0.113.5', port=443), 'python install: connection attempt recorded')
        expect(report['lookup_names'] and has(seen['lookups'], name='telemetry.example.invalid'),
               'python install: looked-up name recorded')
        expect(has(seen['secrets'], path='~/.ssh/id_rsa', result='ok'), 'python install: decoy secret read recorded')
        expect(any(r['program'].endswith('/id') for r in seen['processes']), 'python install: started program recorded')
        expect(has(seen['changes'], path='/tmp/se-installed-marker'), 'python install: write outside its folder recorded')
        expect(install['control'] and install['control_removed'] >= 0, 'python install: control on an empty project ran')
        expect(launch['state'] == 'ran' and launch['commands'][0]['exit'] == 0, 'python launch: started and finished normally')
        seen = launch['observations']
        expect(has(seen['network'], address='198.51.100.7', port=8443), 'python launch: connection attempt recorded')
        expect(has(seen['secrets'], path='~/.aws/credentials'), 'python launch: decoy secret read recorded')
        expect(has(seen['changes'], path='~/.demo-config'), 'python launch: write in the home folder recorded')
        expect(not has(seen['network'], address='203.0.113.5'), 'python launch: control, install-time connection is not repeated here')

        req = project(root / 'nodedemo', {'package.json': json.dumps(NODE), 'setup.js': NODE_SETUP, 'cli.js': NODE_CLI})
        report = runtime.run(req, root / 'nodedemo', chosen)
        print(core.encode(report).decode())
        install, launch = report['scanners']
        expect(install['state'] == 'ran' and install['commands'][0]['command'] == ['npm', 'run', 'postinstall'], 'node install: install script run')
        expect(has(install['observations']['network'], address='203.0.113.6', port=80), 'node install: connection attempt recorded')
        expect(has(install['observations']['changes'], path='/tmp/se-node-marker'), 'node install: write outside its folder recorded')
        expect(has(launch['observations']['secrets'], path='~/.npmrc'), 'node launch: decoy secret read recorded')

        failing = runtime.Settings(engine=args.engine, use=('launch', ), launch=('sh', '-c', 'echo starting; echo "boom: missing part" >&2; exit 3'))
        item = runtime.run(req, root / 'nodedemo', failing)['scanners'][1]['commands'][0]
        expect(item['exit'] == 3 and (item['output'] or '').endswith('boom: missing part'), 'failed command: its last printed lines are kept')
        expect(launch['commands'][0]['output'] is None, 'control: a command that finished normally keeps no output')

        req = project(root / 'windemo', {'pyproject.toml': WINDOW_PYPROJECT, 'se_window.py': WINDOW_MODULE})
        report = runtime.run(req, root / 'windemo', chosen)
        print(core.encode(report).decode())
        install, launch = report['scanners']
        item = launch['commands'][0]
        print('window output:', item['output'])
        expect(report['screen'] and report['image']['desktop'], 'window program: a pretend screen was provided')
        expect(report['image']['prefetch_failed'] == [] and report['image']['prefetched'] == ['psutil'],
               'window program: toolkit comes with the image, other dependency fetched')
        expect(item['timed_out'] and item['output'] is None, 'window program: the window stayed open until the time was up')
        expect(has(launch['observations']['network'], address='198.51.100.9', port=443), 'window program: connection attempt after the window opened recorded')
        expect(has(launch['observations']['changes'], path='~/.window-opened'), 'window program: write after the window opened recorded')
        expect(not any('X11' in str(r.get('address')) or 'se-bus' in str(r.get('address')) for r in launch['observations']['network']),
               'control: the pretend screen and message bus are not listed as connections')

        req = project(root / 'plain', {'README.md': 'nothing to run\n'})
        report = runtime.run(req, root / 'plain', chosen)
        expect([r['state'] for r in report['scanners']] == ['nothing_to_run', 'nothing_to_run'] and report['engine'] is None,
               'control: a project with nothing to run starts no container')
    print(f'{len(problems)} missing')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
