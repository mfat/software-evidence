"""Optional release checks. Only explicitly reviewed release functions may run."""
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

from .core import BASE, sha, require
from .case_plans import compile_flags, daily_drivers
from .inventory_git import source_files


# No path, line range, command or assertion is taken from a model or queue entry.
ADAPTERS = {
    '0e3d2b045f5f7e42ca2e4b4b0731733f968229a9c5de197c54badbdba44200d5': dict(
        record=dict(project='sshpilot', commit='82532a45b280146a6ce8b776a6fdc1264e6a3da6',
                    path='src/sshpilot/plugins/builtin/docker_manager/registry.py',
                    blob='e2130bdde8b649bcc45819b065520bcbff11d6ee', line=107),
        filesha256='afafa45d11b8b52eb8dfc1499252fda7bd541e5f2fc5995de535569340cc5628',
        lines=(103, 111), driver='probes/agent_registry.py',
        method='Give the registry helper two simulated replies. Check that HEAD skips the body, '
               'GET reads it once and both requests specify a 15-second timeout.',
        limit='The simulated replies use no network. The check cannot measure elapsed time.'),
    'c02cc3dc61d9daedf45e03521b62956e553f72e7ae4456cf252f12084d53e8ea': dict(
        record=dict(project='flickterm', commit='c929f518856c4e64c796c62dd1f15f86a2a18e50',
                    path='src/flick-preferences-plugins.c',
                    blob='30eff2ce21f15b608ba0a9c8cd2b1d364200ec04', line=153),
        filesha256='47c970c1efff835b3afc9f4a06ee3d818a4207253bcb3cc96878ceb03d6106c8',
        lines=(144, 167), driver='probes/agent_website.c',
        method='Simulate choosing Website in the plugin details dialog. Check that the launcher '
               'receives the plugin address once. Repeat without plugin information and with Close. '
               'Neither should request a launch.',
        limit='A fake launcher records the request. No plugin, browser or graphical interface runs.'),
    '0019ec94472c5f6bc2856cec801fc6f8d03fb95d40064024d7489265266dba94': dict(
        record=dict(project='sshpilot', commit='82532a45b280146a6ce8b776a6fdc1264e6a3da6',
                    path='src/sshpilot/system_terminal.py',
                    blob='855f8e2925f38d18c8dc4f46f7b1d9b27f7615e1', line=388),
        filesha256='48a56528a59b17d654a25434b3e8f2b4186b0fb2074d74c2530c137bb509e091',
        lines=(303, 456), driver='probes/agent_terminal.py',
        method='Simulate macOS. Record the Ghostty launch, environment and activation in order. '
               'Reject the launch and check that no activation follows.',
        limit='The launcher, environment and delay are simulated. No terminal or SSH session runs.'),
    '005fafad25405d59e72e4c1eaf5cf8db90ce5aacdf280bf620dbfa7299b873a7': dict(
        record=dict(project='sshpilot', commit='82532a45b280146a6ce8b776a6fdc1264e6a3da6',
                    path='src/sshpilot/startup_info.py',
                    blob='35ab6b00915fd20d7c5ad38d0ee9bb9c8bd6054d', line=277),
        filesha256='14ae30a6092ce846dbdb37607d4f5c3a00acd9f6837741112a4f9f4f9fe2431e',
        lines=(247, 291), driver='probes/agent_tools.py',
        method='Simulate tool discovery with verbose mode off and on. Check the version request, '
               'two-second timeout and parsed result. Remove the path and check that no request '
               'occurs.',
        limit='The test supplies a simulated tool path and version response. No installed tool or '
              'startup screen runs.'),
    '3ec372c61dd6b9821f50a2f59722eb84c204af410961d3b5933a6b3a7efa1f60': dict(
        record=dict(project='flickterm', commit='c929f518856c4e64c796c62dd1f15f86a2a18e50',
                    path='src/flick-plugin-catalog.c',
                    blob='3133c675bbd55eb229e4c11711caac398f9a5e6c', line=123),
        filesha256='424e47bc78eb4a830b6290ae8a8564de6f432f24c5d369dc5a29536b4374ea9a',
        lines=(112, 137), driver='probes/agent_catalog.c',
        method='Compare the curl arguments for the default catalog and a local override. Check each '
               'address, protocol, time and size limit. Simulate a failed transfer and check that '
               'the helper returns an error.',
        limit='A fake launcher records the arguments. No real transfer tests whether curl enforces '
              'the limits.'),
    '305503aa5345eb4f256b399255eb0a174f49ee454ef7f3a9f9eece68d7e29f83': dict(
        record=dict(project='flickterm', commit='c929f518856c4e64c796c62dd1f15f86a2a18e50',
                    path='src/flick-hotkey.c',
                    blob='41e8ae9e09edcebba8e002e18271fbab6a556fab', line=387),
        filesha256='7a757d62aea2b85305d521c30878fceaa83e0ccabeed9b383b74c5b60d146821',
        lines=(378, 391), driver='probes/agent_hotkey.c',
        method='Stop the shortcut helper with and without a session and an activation subscription. '
               'Check unsubscribe and Close requests, then check that a second stop sends no more '
               'requests.',
        limit='A simulated desktop bus records requests. The test cannot confirm that a desktop '
              'releases the shortcut.'),
}


ADAPTERS.update(daily_drivers())


def _integration_process(argv, root, env):
    # A private session may include the bus daemon and test server. Bound the
    # whole group, including a compiler or an OpenSSH client on a stuck run.
    with subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          start_new_session=True) as child:
        try:
            return child.wait(timeout=25)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            raise


def _gio_flags(root, env):
    # Only the system pkg-config search path is available. Never inherit flags
    # or a .pc directory from the project, caller or workflow environment.
    data = subprocess.run(['pkg-config','--cflags','--libs','gio-2.0'], check=True,
                          cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, timeout=10, text=True)
    return shlex.split(data.stdout)


def _exercise(adapter, raw, driver, indices=()):
    # Indices are constructed by the local test generator. Never pass supplied text.
    require(type(indices) is tuple and len(indices)<=3 and
            all(type(i) is int and 0<=i<=8 for i in indices), 'Invalid generated input')
    flags = compile_flags(adapter)
    integration = adapter.get('integration')
    if integration and sys.platform!='linux':
        return 'error'
    args = list(map(str,indices))
    start, end = adapter['lines']
    selected = b'\n'.join(raw.splitlines()[start-1:end]) + b'\n'
    with TemporaryDirectory(prefix='reviewed-check-') as home:
        root = Path(home)
        (root/'reviewed.inc').write_bytes(selected)
        script = root/Path(adapter['driver']).name
        script.write_bytes(driver)
        env = dict(PATH='/usr/bin:/bin', LC_ALL='C.UTF-8', HOME=home, TMPDIR=home,
                   XDG_STATE_HOME=str(root/'state'), XDG_CONFIG_HOME=str(root/'config'),
                   XDG_CACHE_HOME=str(root/'cache'), XDG_DATA_HOME=str(root/'data'))

        def invoke(args):
            if integration:
                return _integration_process(args,root,env)
            return subprocess.run(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=15, check=False).returncode

        if script.suffix == '.c':
            helper = root/'check'
            libs = _gio_flags(root,env) if integration in ('bus','guard') else []
            if invoke(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', *flags, str(script),
                       '-o', str(helper), *libs]):
                return 'error'
            prefix = ['dbus-run-session','--'] if integration=='bus' else []
            code = invoke([*prefix, str(helper), *args])
        else:
            code = invoke([sys.executable, '-I', '-S', '-B', str(script), *args])
        return {0: 'pass', 1: 'fail'}.get(code, 'error')


def run(context, repo: Path) -> dict:
    """Read pinned Git bytes again. Never execute the supplied context or a proposal."""
    record = context.get('record')
    ident = record.get('id') if isinstance(record, dict) else None
    adapter = ADAPTERS.get(ident) if isinstance(ident, str) else None
    return _run_adapter(context, repo, adapter)


def _run_adapter(context, repo: Path, adapter) -> dict:
    """Run a local reviewed binding, also used for digest-pinned historical replay."""
    record = context.get('record')
    if not adapter:
        return dict(outcome='not_run', drivers={}, method='No reviewed check is available for this call.',
                    limit='The source record alone does not establish runtime behavior.')
    result = dict(outcome='error', drivers={}, method=adapter['method'], limit=adapter['limit'])
    if 'integration' in adapter:
        result['integration'] = adapter['integration']
    expected = adapter['record']
    try:
        driver = (BASE/adapter['driver']).read_bytes()
        result['drivers'][adapter['driver']] = sha(driver)
        if 'driver_sha256' in adapter and sha(driver) != adapter['driver_sha256']:
            return result
        if (any(record.get(k) != v for k, v in expected.items())
                or context.get('filesha256') != adapter['filesha256']):
            return result
        for path, blob, raw, skip in source_files(repo, expected['commit'], expected['project']):
            if path == expected['path']:
                if not skip and blob == expected['blob'] and raw and sha(raw) == adapter['filesha256']:
                    result['outcome'] = _exercise(adapter, raw, driver)
                break
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # Keep setup and timeout failures distinct from failed behavioral assertions.
    return result
