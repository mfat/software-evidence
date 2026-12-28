"""Drive the packaged Flickterm through real X11 key events on an isolated display."""
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

CASES = ('startup', 'terminal-input', 'new-tab', 'switch-tabs', 'close-tab')

# /bin/sh reads ENV when interactive. The shell identifies its own PTY in the
# window title and records every completed command independently of screen echo.
_INIT = r"""
[ -t 0 ] && [ -t 1 ] && [ "$TERM_PROGRAM" = flickterm ] || exit 1
record() {
    printf '%s %s\n' "$1" "$$" >> "$ENV.events"
}
record start
printf '\033]2;FlickCheck%s\007' "$$"
"""


def _shell(ui, window):
    match = re.fullmatch(r'FlickCheck([1-9][0-9]{0,8})', ui.title(window))
    if match and Path('/proc', match[1]).is_dir():
        return match[1]
    return None


def run(ui):
    with TemporaryDirectory(dir=os.environ['HOME']) as private:
        init = Path(private) / 'shellrc'
        init.write_text(_INIT, encoding='ascii')
        events = init.with_suffix('.events')
        expected = []

        def received(token, pid):
            expected.append(f'{token} {pid}\n')
            ui.wait(lambda: events.is_file() and events.read_bytes() == ''.join(expected).encode('ascii'),
                    'received-' + token)

        def type_marker(token, pid):
            ui.wait(lambda: _shell(ui, window) == pid, 'selected-' + token)
            ui.type('record ' + token)
            ui.key('Return')
            received(token, pid)

        ui.start('--gapplication-app-id=io.github.mfat.flickterm.Evidence',
                 env={'SHELL':'/bin/sh', 'ENV':str(init), 'GSETTINGS_BACKEND':'memory'})
        window = ui.wait(lambda: next((w for w in ui.windows() if _shell(ui, w)), None),
                         'visible-shell')
        ui.focus(window)
        first = ui.wait(lambda: _shell(ui, window), 'first-title')
        received('start', first)
        ui.passed('startup')

        type_marker('alpha', first)
        ui.passed('terminal-input')

        ui.key('ctrl+shift+t')
        second = ui.wait(lambda: (pid := _shell(ui, window)) and pid != first and pid,
                         'second-title')
        received('start', second)
        type_marker('beta', second)
        ui.passed('new-tab')

        ui.key('ctrl+Page_Up')
        type_marker('gamma', first)
        ui.key('ctrl+Page_Down')
        type_marker('delta', second)
        ui.passed('switch-tabs')

        ui.type('exit')
        ui.key('Return')
        ui.wait(lambda: not Path('/proc', second).exists(), 'second-exit')
        type_marker('epsilon', first)
        ui.passed('close-tab')
