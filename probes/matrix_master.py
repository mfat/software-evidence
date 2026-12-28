"""Ask SSH Pilot 6.6.10 to classify responses to a simulated OpenSSH master check."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
from pathlib import Path
import re
import sys
from types import SimpleNamespace

EXCERPT = 'cf015edec814923814e5b94eb891685b4b27a409e26a550b09ca21a9cc3b0106'
TIMEOUTS = (0.5, 2.0)
PATH = '/sample/socket with spaces'
# Fixtures for the imported options and pattern constants. No system ssh or config is used.
OPTIONS = ('-F', '/dev/null', '-o', 'ControlMaster=no', '-o', 'ProxyCommand=false')
STATES = SimpleNamespace(LIVE='live', ABSENT='absent', UNKNOWN='unknown')


class Timeout(Exception):
    pass


OUTCOMES = (
    ((0, b'Master running (pid=42)', b''), 'live', False, 42, ''),
    ((0, b'', b''), 'live', False, None, 'the master did not report a pid'),
    ((1, b'Connection refused', b''), 'absent', False, None, ''),
    ((1, b'', b'master hello exchange failed'), 'unknown', True, None,
     'the socket accepted the connection but did not answer as a master'),
    ((1, b'Other condition', b''), 'unknown', True, None,
     'the check failed for an unrecognized reason'),
    (Timeout, 'unknown', False, None, 'the check timed out'),
    (FileNotFoundError, 'unknown', False, None, 'ssh is unavailable'),
    (OSError, 'unknown', False, None, 'the check could not run'),
)


def check(code, timeout, outcome):
    reply, state, may_retry, pid, reason = outcome
    calls = []

    def run(argv, **kwargs):
        calls.append((tuple(argv), kwargs))
        if not isinstance(reply, tuple):
            raise reply()
        status, err, out = reply
        return SimpleNamespace(returncode=status, stderr=err, stdout=out)

    scope = dict(__builtins__={'FileNotFoundError': FileNotFoundError, 'OSError': OSError, 'int': int},
                 subprocess=SimpleNamespace(run=run, TimeoutExpired=Timeout, SubprocessError=RuntimeError),
                 CONTROL_COMMAND_OPTIONS=OPTIONS, MasterState=STATES, ControlMasterProbe=SimpleNamespace,
                 _MASTER_PID_PATTERN=re.compile(rb'\(pid=(\d+)\)'),
                 _HANDSHAKE_FAILED_PATTERN=re.compile(rb'master hello exchange failed|mux_client_request_alive'),
                 output_shows_no_master=lambda data: data == b'Connection refused')
    exec(code, scope)
    probe, retry = scope['_probe_control_master_once'](PATH, timeout=timeout)
    argv = ('ssh', *OPTIONS, '-o', 'ControlPath=' + PATH, '-O', 'check', 'sshpilot-controlmaster')
    return (calls == [(argv, dict(capture_output=True, timeout=timeout, check=False))]
            and probe.path == PATH and probe.state == state and retry is may_retry
            and getattr(probe, 'pid', None) == pid and getattr(probe, 'reason', '') == reason)


def main(args):
    cases = {(str(a), str(b)): (timeout, outcome) for (a, timeout), (b, outcome)
             in product(enumerate(TIMEOUTS), enumerate(OUTCOMES))}
    if args and args not in cases:
        return 2
    raw = Path('reviewed.inc').read_bytes()
    if sha256(raw).hexdigest() != EXCERPT:
        return 2
    code = compile(raw, 'reviewed.inc', 'exec')
    selected = [cases[args]] if args else cases.values()
    return 0 if all(check(code, *inputs) for inputs in selected) else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main(tuple(sys.argv[1:])))
    except Exception:
        raise SystemExit(2)
