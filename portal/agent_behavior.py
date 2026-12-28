"""Optional release checks. Only two reviewed function bodies have an adapter."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .core import BASE, sha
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
    '65d9dd927736f7e1fdb66d9c58f61a23255d6f83ef9430d3237b89f63cb595c4': dict(
        record=dict(project='flickterm', commit='0caea0ef1734c2a1b643c4f415d61abacfc8ec13',
                    path='src/flick-preferences-plugins.c',
                    blob='30eff2ce21f15b608ba0a9c8cd2b1d364200ec04', line=153),
        filesha256='47c970c1efff835b3afc9f4a06ee3d818a4207253bcb3cc96878ceb03d6106c8',
        lines=(144, 167), driver='probes/agent_website.c',
        method='Simulate choosing Website in the plugin details dialog. Check that the launcher '
               'receives the plugin address once. Repeat without plugin information and with Close. '
               'Neither should request a launch.',
        limit='A fake launcher records the request. No plugin, browser or graphical interface runs.'),
}


def _exercise(adapter, raw, driver):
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
            return subprocess.run(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=15, check=False).returncode

        if script.suffix == '.c':
            helper = root/'check'
            if invoke(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', str(script), '-o', str(helper)]):
                return 'error'
            code = invoke([str(helper)])
        else:
            code = invoke([sys.executable, '-I', '-S', '-B', str(script)])
        return {0: 'pass', 1: 'fail'}.get(code, 'error')


def run(context, repo: Path) -> dict:
    """Read pinned Git bytes again. Never execute the supplied context or a proposal."""
    record = context.get('record')
    ident = record.get('id') if isinstance(record, dict) else None
    adapter = ADAPTERS.get(ident) if isinstance(ident, str) else None
    if not adapter:
        return dict(outcome='not_run', drivers={}, method='No reviewed check is available for this call.',
                    limit='The source record alone does not establish runtime behavior.')
    result = dict(outcome='error', drivers={}, method=adapter['method'], limit=adapter['limit'])
    expected = adapter['record']
    try:
        driver = (BASE/adapter['driver']).read_bytes()
        result['drivers'][adapter['driver']] = sha(driver)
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
