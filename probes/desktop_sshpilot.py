"""Drive the released SSH Pilot through X11 keys inside the throwaway desktop."""
import os
from pathlib import Path
import re
import time


CASES = ('startup', 'fullscreen', 'local-shell', 'second-shell', 'previous-tab')

# An interactive shell reports its own identity only after it has a real terminal.
# These functions are defined in a new home, never in the release or its process.
# Ctrl+G provides a fresh input acknowledgement without inserting any text.
_BASHRC = r"""
if [[ $- == *i* && -t 0 && -t 1 ]]; then
    unset HISTFILE
    pilotfocus()  { printf '%s\n' "$BASHPID" > "$HOME/.pilot-focus-$BASHPID"; }
    bind -x '"\C-g":pilotfocus'
    pilotfirst()  { printf '%s\n' "$BASHPID" >> "$HOME/.pilot-first"; }
    pilotsecond() { printf '%s\n' "$BASHPID" >> "$HOME/.pilot-second"; }
    pilotback()   { printf '%s\n' "$BASHPID" >> "$HOME/.pilot-back"; }
    PROMPT_COMMAND='printf "%s\n" "$BASHPID" > "$HOME/.pilot-ready-$BASHPID"'
fi
"""


def _terminals(home):
    """Map ready Bash process IDs to live kernel PTYs. Ignore incomplete markers."""
    result = {}
    for path in home.glob('.pilot-ready-*'):
        pid = path.name.removeprefix('.pilot-ready-')
        if not pid.isdecimal() or path.read_bytes() != (pid+'\n').encode():
            continue
        try:
            tty = os.readlink('/proc/'+pid+'/fd/0')
        except FileNotFoundError:
            continue
        if re.fullmatch(r'/dev/pts/[0-9]+', tty):
            result[pid] = tty
    return result


def _send(ui, home, name, pid):
    marker = home/('.pilot-'+name)
    if marker.exists():
        raise ValueError('unexpected-shell-marker')
    # A prompt can exist before GTK transfers keyboard focus. Require a new
    # Readline acknowledgement from the intended shell on every selection.
    # Only this non-printing readiness signal may repeat. Send the command once.
    response = home/('.pilot-focus-'+pid)
    response.unlink(missing_ok=True)
    confirm_after = None

    def focused():
        nonlocal confirm_after
        if confirm_after is not None and time.monotonic() < confirm_after:
            return False
        if response.exists() and response.read_bytes() == (pid+'\n').encode():
            response.unlink()
            if confirm_after is not None:
                return True
            # window_tabs.py defers focus for 50 ms and retries up to 350
            # ms later. Check the target again beyond that transition.
            confirm_after = time.monotonic()+0.55
            return False
        ui.key('ctrl+g')
        return False

    ui.wait(focused, label='keyboard-'+name, timeout=8)
    ui.type('pilot'+name)
    ui.key('Return')
    ui.wait(lambda: marker.exists() and marker.read_bytes() == (pid+'\n').encode(),
            label='input-'+name)


def run(ui):
    home = Path.home()
    with (home/'.bashrc').open('x', encoding='ascii') as f:
        f.write(_BASHRC)
    ui.start(env={'LANGUAGE':'C', 'SHELL':'/bin/bash'})
    window = ui.wait(lambda: next((w for w in ui.windows() if ui.title(w)=='SSH Pilot'), None),
                     label='pilot-window', timeout=60)
    ui.focus(window)
    ui.passed('startup')

    def fullscreen():
        state = ui.cmd('xprop','-id',str(window),'_NET_WM_STATE')
        return '_NET_WM_STATE_FULLSCREEN' in state

    if fullscreen():
        raise ValueError('unexpected-fullscreen')
    ui.key('F11')
    ui.wait(fullscreen, label='enter-fullscreen')
    ui.key('F11')
    ui.wait(lambda: window in ui.windows() and not fullscreen(), label='leave-fullscreen')
    ui.passed('fullscreen')

    ui.focus(window)
    if _terminals(home):
        raise ValueError('unexpected-shell')
    ui.key('ctrl+shift+t')
    first = ui.wait(lambda: _terminals(home), label='first-pty')
    (pid1,) = first
    _send(ui,home,'first',pid1)
    ui.passed('local-shell')

    ui.key('ctrl+shift+t')
    second = ui.wait(lambda: _terminals(home).keys()-first.keys(), label='second-pty')
    (pid2,) = second
    _send(ui,home,'second',pid2)
    running = _terminals(home)
    if (running.get(pid1) != first[pid1] or not running.get(pid2)
            or running[pid1] == running[pid2]):
        raise ValueError('missing-distinct-ptys')
    ui.passed('second-shell')

    ui.key('ctrl+Page_Up')
    _send(ui,home,'back',pid1)
    if _terminals(home) != running:
        raise ValueError('unexpected-final-shells')
    ui.passed('previous-tab')
