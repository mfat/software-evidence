"""Inspect five SSH Pilot decisions with in-memory transports and process doubles."""
from __future__ import annotations

import ast
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace as Box

WINDOW = "src/sshpilot/window.py"
CHECK = "src/sshpilot/update_checker.py"
REGISTRY = "src/sshpilot/plugins/registry_client.py"
WAKE = "src/sshpilot/daemon/pre_connection_command.py"
PLUGIN = "src/sshpilot/plugins/api.py"
UPDATE = "src/sshpilot/self_update.py"
BUNDLE = "src/sshpilot/appimage_env.py"

PINS = {
    WINDOW: "684880788c5e03e9e2e73117df2a91278592a5d01acc2f77e8c26b40825c2777",
    CHECK: "d06561b6c32591ad123bca1b3f9ea645f43b21fc07366da6a4f7bbc3d3bba985",
    REGISTRY: "ffab069b614f0859ad8a2e36237dd1c8083f7b444f9fb2bea8006ba585de5255",
    WAKE: "5cc19881cd3369f6695e865d2a75b445810dc99d28f38910123d77021819828e",
    PLUGIN: "c26eed1f4fa123ea6ff7f216b4510d8d493853519764b3e5e2318a5542ed2243",
    UPDATE: "89412607b7e17b8b3da5de804bf43279251f7aacfba8ea73b25ecb50c68ea008",
    BUNDLE: "f2153ecdc8ff355a1fe998e8fc0144a05a70cfa5bd315bf9b71594a9a0eb8c4d",
}


def noop(*args, **kwargs):
    pass


def selected(tree, names, *, imports=None, **context):
    """Compile only listed constants and undecorated functions, without class bodies."""
    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        return (imports or {})[name]

    allowed = (bool, bytes, dict, int, str, tuple, len, list, isinstance, type, Exception,
               ValueError, KeyError, AttributeError, ConnectionRefusedError, OSError)
    builtins = {obj.__name__: obj for obj in allowed}
    builtins["__import__"] = fake_import
    context.update(__builtins__=builtins, logger=Box(debug=noop, info=noop, warning=noop,
                                                     exception=noop, error=noop))
    defs = {}
    for item in tree.body:
        if isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name):
            defs[item.targets[0].id] = item
        if isinstance(item, ast.FunctionDef):
            defs[item.name] = item
        if isinstance(item, ast.ClassDef):
            for method in item.body:
                if isinstance(method, ast.FunctionDef):
                    defs[item.name + "." + method.name] = method
    nodes = [defs[name] for name in names]
    if any(getattr(node, "decorator_list", None) for node in nodes):
        raise ValueError("Unexpected decorator")
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<reviewed>", "exec"), context)
    return Box(**{name.split(".")[-1]: context[name.split(".")[-1]] for name in names})


def startup(trees):
    # Run the worker synchronously. Both the installer preference and GUI are doubles.
    requests, results, cleanups = [], [], []
    replies = iter([b'{"tag_name":"v1.1"}', b'{"tag_name":"v1.0"}'])

    def opener(request, *, timeout, context):
        requests.append((request, timeout))
        return BytesIO(next(replies))

    check = selected(trees[CHECK], ["GITHUB_API_URL", "parse_version", "compare_versions",
        "get_latest_version", "check_for_updates", "check_for_updates_async"],
        __version__="1.0", json=json, Request=lambda url, headers: (url, headers),
        urlopen=opener, _ssl_context=noop, URLError=OSError, HTTPError=OSError,
        threading=Box(Thread=lambda target, daemon: Box(start=target)))
    window = selected(trees[WINDOW], ["MainWindow._start_post_paint_services"],
        imports={"installer_update_choice": Box(apply_installer_choice=noop),
                 "self_update": Box(discard_downloads=lambda: cleanups.append(True))},
        check_for_updates_async=check.check_for_updates_async, GLib=Box(idle_add=lambda fn, *args: fn(*args)))
    settings = {}
    ui = Box(config=Box(get_setting=settings.get), _schedule_preferences_preload=noop,
             _handle_update_check_result=lambda version, automatic: results.append((version, automatic)))
    window._start_post_paint_services(ui)
    settings["updates.check_on_startup"] = True
    window._start_post_paint_services(ui)
    settings["updates.check_on_startup"] = False
    window._start_post_paint_services(ui)
    expected = (("https://api.github.com/repos/mfat/sshpilot/releases/latest",
                 {"User-Agent": "sshPilot/1.0", "Accept": "application/vnd.github.v3+json"}), 5)
    return (requests == [expected, expected] and results == [("1.1", True), (None, True)]
            and cleanups == [True, True])


def catalog(trees):
    # Both replies contain valid JSON so parsing alone cannot explain a rejection.
    limit = 4 * 1024 * 1024
    requests, reads = [], []
    payloads = iter([b'{"schemaVersion":1}'.ljust(size) for size in (limit, limit + 1)])

    class Reply(BytesIO):
        def read(self, size=-1):
            reads.append(size)
            return super().read(size)

    def opener(request, *, timeout, context):
        requests.append((request, timeout))
        return Reply(next(payloads))

    class Refused(Exception):
        pass

    api = Box(Request=lambda url, headers: url, urlopen=opener)
    unit = selected(trees[REGISTRY], ["DEFAULT_REGISTRY_URL", "HTTP_TIMEOUT", "_MAX_INDEX_BYTES",
        "_read_url", "fetch_index"], urllib=Box(request=api, error=Box(URLError=OSError, HTTPError=OSError)),
        _user_agent=lambda: "fixture", _ssl_ctx=noop, json=json, RegistryError=Refused, _=str)
    accepted = unit.fetch_index()
    try:
        unit.fetch_index()
    except Refused as exc:
        url = "https://raw.githubusercontent.com/mfat/sshpilot-plugins/main/plugins.json"
        return (accepted == {"schemaVersion": 1} and requests == [(url, 10)] * 2
                and reads == [limit + 1] * 2 and "too large" in str(exc))
    return False


def wake(trees):
    attempts, packets = [], []
    outcomes = iter([None, ConnectionRefusedError, TimeoutError])

    def connect(address, *, timeout):
        attempts.append((address, timeout))
        outcome = next(outcomes)
        if outcome:
            raise outcome()
        return BytesIO()

    unit = selected(trees[WAKE], ["WAKE_PROBE_TIMEOUT_SECONDS", "probe_port", "_elapsed_ms",
        "PreConnectionCommandRunner._wake_stage"], imports={"socket": Box(create_connection=connect)},
        PreCommandPhase=Box(RUNNING=1, FINISHED=2), PreCommandStage=Box(WAKE=1))
    settings = Box(hostname="fixture.invalid", target_port=2200)
    worker = Box(_probe=unit.probe_port, _publish=noop, _clock=lambda: 0,
                 _send_wake=lambda cfg: (packets.append(cfg) is None, ""))
    counts = []
    for _ in range(3):
        unit._wake_stage(worker, settings, waits=False, connection_id="test", scope_id="scope",
                         kind=Box(value="test"))
        counts.append(len(packets))
    return (attempts == [(("fixture.invalid", 2200), 1.5)] * 3 and packets == [settings]
            and counts == [0, 0, 1])


def local_command(trees):
    launches = []
    env = {"FIXTURE": "synthetic"}
    tools = {"sh": "/fixture/sh", "flatpak-spawn": "/fixture/spawn"}
    flatpak = False

    def run(argv, **options):
        launches.append((argv, options))
        return Box(returncode=0, stdout="", stderr="")

    class Failure(Exception):
        def __init__(self, reason, **kwargs):
            self.reason, self.diagnostic = reason, ""

    failures = Box(LocalCommandFailure=Failure,
                   LocalCommandFailureReason=Box(EMPTY_COMMAND=1, HOST_EXECUTOR_UNAVAILABLE=2, TIMED_OUT=3))
    imports = {"subprocess": Box(run=run), "shutil": Box(which=tools.get), "os": Box(environ=env),
               "platform_utils": Box(is_flatpak=lambda: flatpak), "_command_failure": failures}
    unit = selected(trees[PLUGIN], ["_local_shell_argv", "PluginContext._run_local_command",
        "PluginContext.run_local_command"], imports=imports, _windows=lambda: False, _spawn_kwargs=dict,
        CommandResult=lambda *parts: parts)
    ctx = Box(_run_local_command=lambda *a, **kw: unit._run_local_command(ctx, *a, **kw))
    direct = unit.run_local_command(ctx, "fixture", timeout=7, input="sample")
    flatpak = True
    host = unit.run_local_command(ctx, "fixture", timeout=7, input="sample")
    del tools["flatpak-spawn"]
    unavailable = unit.run_local_command(ctx, "fixture")
    return (direct == host == (0, "", "") and unavailable[0] == -1
            and [argv for argv, _ in launches] == [["/fixture/sh", "-lc", "fixture"],
                ["/fixture/spawn", "--host", "sh", "-lc", "fixture"]]
            and all(opts["env"] == env and opts["env"] is not env and opts["timeout"] == 7
                    and opts["input"] == "sample" for _, opts in launches))


def restart(trees):
    launches = []
    env = {"APPDIR": "/bundle", "APPIMAGE": "/fixture/AppImage", "SSHPILOT_APPIMAGE_CWD": "/start",
           "SSHPILOT_APPIMAGE_VARS": "PATH EXTRA", "SSHPILOT_APPIMAGE_HOST_PATH": "/host",
           "PATH": "/bundle/bin", "EXTRA": "bundle-only", "KEEP": "unchanged"}
    system = Box(environ=env, path=Box(isfile=lambda path: True, realpath=str,
                                      isdir=lambda path: True, expanduser=lambda path: "/home"))
    bundle = selected(trees[BUNDLE], ["VARS_KEY", "HOST_PREFIX", "CWD_KEY", "_BOOKKEEPING_PREFIX",
        "active", "host_environment", "host_cwd"], os=system)
    child = Box(Popen=lambda argv, **kw: launches.append((argv, kw)), DEVNULL="null")
    unit = selected(trees[UPDATE], ["APPIMAGE", "_KEPT_OPTIONS", "_appimage_path", "request_restart",
        "take_restart_request", "launch_requested", "_launch_appimage"], _requested=None,
        sys=Box(argv=["old", "--isolated", "fixture.invalid", "-v"]), os=system, appimage_env=bundle,
        subprocess=child, discard_downloads=noop)
    unit.request_restart(Box(kind="appimage", version="test"))
    unit.launch_requested()
    if len(launches) != 1:
        return False
    unit.launch_requested()  # An ordinary second quit has no pending request.
    expected = {"APPDIR": "/bundle", "APPIMAGE": "/fixture/AppImage", "PATH": "/host", "KEEP": "unchanged"}
    return launches == [(["/fixture/AppImage", "--isolated", "-v"],
                         dict(env=expected, cwd="/start", stdin="null", start_new_session=True, close_fds=True))]


CASES = (("ssh-startup-check", startup), ("ssh-plugin-catalog-limit", catalog),
         ("ssh-wake-probe", wake), ("ssh-plugin-local-command", local_command),
         ("ssh-restart-environment", restart))


def main():
    try:
        sources = {}
        for name, digest in PINS.items():
            path = Path(name)
            if path.is_symlink() or not path.is_file() or path.resolve() != Path.cwd() / path:
                return 2
            raw = path.read_bytes()
            if sha256(raw).hexdigest() != digest:
                return 2
            sources[name] = raw
        trees = {name: ast.parse(raw) for name, raw in sources.items()}
    except Exception:
        return 2
    passed = True
    for name, test in CASES:
        try:
            ok = test(trees) is True
        except Exception:
            ok = False
        print(name, "pass" if ok else "fail")
        passed &= ok
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
