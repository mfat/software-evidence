"""Explicit isolated Linux test. Never invoked by project discovery."""

import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from portal import core
from portal import workflow_receipts as receipts

HERE = Path(__file__).resolve().parent
SCENE = HERE / 'scenario.py'
COMMIT = '82532a45b280146a6ce8b776a6fdc1264e6a3da6'


def exercise(root, variant):
    home = root / variant
    home.mkdir(mode=0o700)
    env = {
        k: os.environ[k]
        for k in ('PATH', 'LD_LIBRARY_PATH', 'GI_TYPELIB_PATH', 'XDG_DATA_DIRS')
        if k in os.environ
    }
    number = 100 + secrets.randbelow(400)
    env.update(
        HOME=str(home),
        DISPLAY=f'127.0.0.1:{number}',
        XAUTHORITY=str(home / 'auth'),
        PYTHONPATH=str(root / 'src'),
        PYTHONDONTWRITEBYTECODE='1',
        GSK_RENDERER='cairo',
        GTK_A11Y='none',
        LC_ALL='C.UTF-8',
    )
    (home / 'auth').touch(mode=0o600)
    subprocess.run(['xauth', 'add', env['DISPLAY'], '.', secrets.token_hex(16)], env=env, check=True)
    with subprocess.Popen(
        [
            'Xvfb',
            f':{number}',
            '-nolisten',
            'local',
            '-nolisten',
            'unix',
            '-listen',
            'tcp',
            '-auth',
            env['XAUTHORITY'],
        ],
        env=env,
    ) as display:
        try:
            deadline = time.monotonic() + 8
            while subprocess.call(
                ['xdpyinfo'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2
            ):
                core.require(
                    time.monotonic() < deadline and display.poll() is None, 'Display unavailable'
                )
                time.sleep(0.05)
            run = secrets.token_hex(16)
            raw = subprocess.check_output(
                ['/usr/bin/python3', '-s', SCENE, variant, run], cwd=home, env=env, timeout=35
            )
            row = json.loads(raw)
            core.require(row['run'] == run and row['variant'] == variant, 'Mixed runs')
            path = home / 'remote/sample.bin'
            actual = core.sha(path.read_bytes()) if path.exists() else None
            core.require(
                actual == row['after']
                and core.sha((home / 'sample.bin').read_bytes()) == row['source'],
                'Independent file check failed',
            )
            row['upload_passed'] = actual == row['source']
            row['mutation'] = (
                core.sha(receipts.MUTATION.encode()) if variant == 'disconnected' else None
            )
            return row
        finally:
            display.terminate()


def main(clone, out):
    core.require(
        {line.split(':')[0].strip() for line in Path('/proc/net/dev').read_text().splitlines()[2:]}
        == {'lo'},
        'Run only in a loopback-only disposable Linux environment',
    )
    archive = subprocess.check_output(['git', '-C', clone, 'archive', COMMIT, 'src'])
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        subprocess.run(['tar', '-x', '-C', root], input=archive, check=True)
        binaries = [
            '/usr/bin/python3',
            '/usr/lib/openssh/sftp-server',
            shutil.which('Xvfb'),
            shutil.which('xdotool'),
        ]
        data = {
            'test': receipts.TEST,
            'repo': 'mfat/sshpilot',
            'commit': COMMIT,
            'build': core.sha(archive),
            'runner': core.sha(Path(__file__).read_bytes() + SCENE.read_bytes()),
            'environment': core.sha(
                core.encode(
                    [
                        platform.machine(),
                        platform.release(),
                        [core.sha(Path(f).read_bytes()) for f in binaries],
                    ]
                )
            ),
            'runs': [],
        }
        for variant in receipts.EXPECTED:
            row = exercise(root, variant)
            row['binding'] = receipts.binding(data, row)
            data['runs'].append(row)
        receipts.validate(data, data)
        out.mkdir(exist_ok=True)
        raw = core.encode(data)
        (out / 'sshpilot.workflow.json').write_bytes(raw)
        (out / 'sshpilot.json').write_bytes(
            core.encode({'repo': data['repo'], 'commit': COMMIT, 'workflow': core.sha(raw)})
        )


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
