"""Exercise only the startup tool inventory method with fake tool discovery."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace


def main():
    raw = Path('reviewed.inc').read_bytes()
    if sha256(raw).hexdigest() != '8cbd923bd8620665d8594ee38d16da339ec4add4105e30d6461d7a95811c0c37':
        return 2

    calls = []

    def run(argv, **options):
        calls.append((argv, options))
        return SimpleNamespace(stdout='sshpass 1.23\n', stderr='')

    # The only import resolves to a recorder. No programs are located or run.
    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        return {'subprocess': SimpleNamespace(run=run)}[name]

    scope = dict(__builtins__={'bool': bool, 'len': len, 'Exception': Exception,
                               '__import__': fake_import},
                 shutil=SimpleNamespace(which=lambda program: None),
                 get_sshpass_path=lambda: path, hidden_console_kwargs=dict)
    exec(compile(dedent(raw.decode('utf-8')), 'reviewed.inc', 'exec'), scope)
    tool = '/sample/sshpass'
    check = ([tool, '-V'], {'capture_output': True, 'text': True, 'timeout': 2})
    for verbose, path, expected, version in [
            (False, tool, [], 'unknown'), (True, tool, [check], '1.23'), (True, None, [], None)]:
        calls.clear()
        info = scope['_get_tools_info'](SimpleNamespace(verbose=verbose))
        available = bool(path)
        if calls != expected or info['sshpass'] != dict(
                available=available, path=path, executable=available, version=version):
            return 1
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(2)
