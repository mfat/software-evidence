"""Exercise only open_system_terminal with a synthetic macOS launcher."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace


def main():
    raw = Path('reviewed.inc').read_bytes()
    if sha256(raw).hexdigest() != '5f602f0a12e4ca9e8f14cfd80dee621c2deb152f18f886c68be8871a9822425c':
        return 2

    events = []
    parent = {'BASE': 'kept', 'CHOICE': 'original'}

    def launch(argv, **options):
        events.append((argv, options))
        if refused:
            raise OSError('simulated launch failure')

    # This branch gets a fake environment and cannot sleep, import or start a process.
    scope = dict(__builtins__={'Exception': Exception, 'len': len},
                 is_macos=lambda: True, is_windows=lambda: False,
                 _CONTROL_CHARS=frozenset(chr(c) for c in range(32)) | {'\x7f'},
                 os=SimpleNamespace(environ=parent, path=SimpleNamespace(basename=lambda app: app)),
                 subprocess=SimpleNamespace(Popen=launch),
                 time=SimpleNamespace(sleep=lambda delay: events.append(('delay', delay))),
                 logger=SimpleNamespace(error=lambda message: None))
    exec(compile(raw, 'reviewed.inc', 'exec'), scope)
    command = 'ssh example.invalid'
    start = (['open', '-na', 'Ghostty', '--args', '-e', command],
             {'start_new_session': True, 'env': {'BASE': 'kept', 'CHOICE': 'override'}})
    activate = (['osascript', '-e', 'tell application "Ghostty" to activate'], {})
    for refused, success, expected in [(False, True, [start, ('delay', 0.5), activate]),
                                       (True, False, [start])]:
        events.clear()
        result = scope['open_system_terminal'](['open', '-a', 'Ghostty'], command,
                                               environment={'CHOICE': 'override'})
        if (result is not success or events != expected
                or parent != {'BASE': 'kept', 'CHOICE': 'original'}):
            return 1
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(2)
