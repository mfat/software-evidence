"""Exercise SSH Pilot request and port decisions with in-memory replies only."""
from __future__ import annotations

import ast
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from ipaddress import IPv4Address
import json
from pathlib import Path
import re
from types import SimpleNamespace as Box
from urllib.parse import urlsplit

BW = "src/sshpilot/bitwarden_setup.py"
PLUGIN = "src/sshpilot/plugins/api.py"
UPDATE = "src/sshpilot/self_update.py"
WAKE = "src/sshpilot/wol.py"
PORTS = "src/sshpilot/port_utils.py"
PINS = {
    BW: "098132c41a4946ff77ac34ac003972ae9092096188bf83117152b744b7c11751",
    PLUGIN: "c26eed1f4fa123ea6ff7f216b4510d8d493853519764b3e5e2318a5542ed2243",
    UPDATE: "89412607b7e17b8b3da5de804bf43279251f7aacfba8ea73b25ecb50c68ea008",
    WAKE: "954e01321bb6d34ce208a74a90114337a5377a5ea1dd38b93a5de351ede0b170",
    PORTS: "1ad35cc249b27ba1f560c28ebdbc0a9c6f0ecf0ed5098e7875d688e28c931ea2",
}


def noop(*args, **kwargs):
    pass


def selected(tree, *names, imports=None, **scope):
    """Load only the named assignments and functions. All imports go to test doubles."""
    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        return (imports or {})[name]

    allowed = (bool, bytes, dict, int, str, len, range, min, max, isinstance, getattr,
               staticmethod, Exception, ValueError, RuntimeError, OSError, FileNotFoundError)
    builtins = {item.__name__: item for item in allowed}
    builtins["__import__"] = fake_import
    scope.update(__builtins__=builtins, logger=Box(debug=noop, info=noop, warning=noop))
    defs = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            defs[node.targets[0].id] = node
        if isinstance(node, ast.FunctionDef):
            defs[node.name] = node
        if isinstance(node, ast.ClassDef):
            for fn in node.body:
                if isinstance(fn, ast.FunctionDef):
                    defs[node.name + "." + fn.name] = fn
    nodes = [defs[name] for name in names]
    for node in nodes:
        for decorator in getattr(node, "decorator_list", ()):
            if not isinstance(decorator, ast.Name) or decorator.id != "staticmethod":
                raise ValueError("Unexpected decorator")
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<reviewed>", "exec"), scope)
    return Box(**{name: scope[name] for name in (n.split(".")[-1] for n in names)})


def bitwarden(trees):
    calls = []
    platform = Box(machine=lambda: "aarch64", system=lambda: "Linux")
    asset = "bw-linux-arm64-1.0.zip"
    replies = iter([
        [{"tag_name": "desktop-v2.0", "assets": [{"name": asset}]},
         {"tag_name": "cli-v2.0", "assets": [{"name": "bw-linux-2.0.zip"}]},
         {"tag_name": "cli-v1.0", "assets": [{"name": asset}]}],
        [{"tag_name": "cli-v2.0", "assets": [{"name": "bw-linux-2.0.zip"}]}],
    ])

    def opener(req, *, timeout, context):
        calls.append((req, timeout, context))
        return BytesIO(json.dumps(next(replies)).encode())

    app = selected(trees[BW], "_GITHUB_CLI_RELEASES", "_fetch_url", "_latest_cli_release",
                   json=json, platform=platform, _=str, _ssl_context=lambda: "context",
                   Request=lambda url, headers: (url, headers), urlopen=opener)
    found = app._latest_cli_release()
    try:
        app._latest_cli_release()
    except RuntimeError as exc:
        destination = "https://api.github.com/repos/bitwarden/clients/releases?per_page=100"
        request = (destination, {"User-Agent": "sshpilot-bitwarden-setup"})
        return (found == ("1.0", asset) and calls == [(request, 120, "context")] * 2
                and str(exc) == "Could not find a Bitwarden CLI release for this platform.")
    return False


def plugin_get(trees):
    calls = []

    def opener(req, *, timeout):
        calls.append((req, timeout))
        response = BytesIO(b"sample")
        response.status, response.headers = 200, {}
        return response

    fake = Box(request=Box(Request=lambda url, **kw: (url, kw), urlopen=opener),
               error=Box(HTTPError=OSError))
    app = selected(trees[PLUGIN], "_HttpFacade.get", "_HttpFacade._request",
                   imports={"urllib.request": fake, "urllib.error": fake}, HttpResponse=Box)
    urls = ["https://plugin.invalid/data", "http://plugin.invalid/data"]
    replies = [app.get(app, url) for url in urls]
    try:
        app.get(app, "file:///sample")
    except ValueError as exc:
        args = dict(method="GET", headers={}, data=None)
        return (str(exc) == "ctx.http only supports http(s) URLs"
                and calls == [((url, args), 30) for url in urls]
                and replies == [Box(status=200, headers={}, text="sample")] * 2)
    return False


def update(trees):
    class UpdateError(Exception):
        pass

    calls, reads = [], []
    start = "https://updates.invalid/latest"
    checker = Box(GITHUB_API_URL=start, _ssl_context=lambda: "context")

    class Reply(BytesIO):
        def read(self):
            reads.append(self)
            return super().read()

    good = Reply(b'{"tag_name":"v1.2"}')
    good.geturl = lambda: "https://mirror.invalid/latest"
    changed = Reply(b"{}")
    changed.geturl = lambda: "http://mirror.invalid/latest"
    responses = iter((good, changed))

    def opener(req, *, timeout, context):
        calls.append((req, timeout, context))
        return next(responses)

    app = selected(trees[UPDATE], "_TIMEOUT", "_open", "_latest_release",
                   imports={"update_checker": checker}, UpdateError=UpdateError,
                   __version__="sample", json=json, urlsplit=urlsplit,
                   Request=lambda url, headers: (url, headers), urlopen=opener)
    release = app._latest_release()
    try:
        app._latest_release()
    except UpdateError as exc:
        if str(exc) != "redirected away from https" or not changed.closed:
            return False
    else:
        return False
    checker.GITHUB_API_URL = "http://updates.invalid/latest"
    try:
        app._latest_release()
    except UpdateError as exc:
        headers = {"User-Agent": "sshPilot/sample", "Accept": "application/vnd.github+json"}
        return (str(exc) == "not an https address: " + checker.GITHUB_API_URL
                and calls == [((start, headers), 30, "context")] * 2
                and good.closed and reads == [good] and release == {"tag_name": "v1.2"})
    return False


def windows_arp(trees):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return Box(stdout="  192.0.2.40  02-00-00-00-00-01  dynamic\n"
                          "  192.0.2.4   02-AA-BB-CC-DD-EE  dynamic\n")

    app = selected(trees[WAKE], "_MAC_RE", "normalize_mac", "validate_mac", "_read_arp_windows",
                   "get_mac_from_arp", re=re, platform=Box(system=lambda: "Windows"),
                   _resolve_host_to_ip=lambda host, port: host,
                   subprocess=Box(run=run), hidden_console_kwargs=dict)
    found = app.get_mac_from_arp("192.0.2.4", trigger_first=False)
    missing = app.get_mac_from_arp("192.0.2.5", trigger_first=False)
    expected = (["arp", "-a"], dict(capture_output=True, text=True, timeout=5))
    return found == "02:aa:bb:cc:dd:ee" and missing is None and calls == [expected] * 2


def windows_ports(trees):
    calls = []
    rows = ("TCP  [::1]:8100  [::]:0          ABHÖREN  18\n"
            "TCP  127.0.0.1:8101  192.0.2.1:83  ESTABLISHED  19\n"
            "UDP  127.0.0.1:8102  *:0          sample   20\n")
    codes = iter((0, 1))

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return Box(returncode=next(codes), stdout=rows)

    app = selected(trees[PORTS], "PortChecker._get_ports_via_netstat",
                   "PortChecker._get_ports_via_windows_netstat", sys=Box(platform="win32"),
                   subprocess=Box(run=run), hidden_console_kwargs=dict, PortInfo=Box)
    checker = Box(_get_ports_via_windows_netstat=lambda: app._get_ports_via_windows_netstat(None))
    found = app._get_ports_via_netstat(checker)
    failed = app._get_ports_via_netstat(checker)
    expected = (["netstat", "-ano"], dict(capture_output=True, encoding="oem",
                                         errors="replace", timeout=10))
    return (found == [Box(port=8100, address="::1", protocol="tcp", pid=18)]
            and failed == [] and calls == [expected] * 2)


def sockets(factory, **kwargs):
    return Box(socket=factory, AF_INET="ipv4", SOCK_STREAM="tcp", SOCK_DGRAM="udp",
               SOL_SOCKET="socket", SO_REUSEADDR="reuse", SO_BROADCAST="broadcast", **kwargs)


def arp_trigger(trees):
    events = []
    ip = "192.0.2.7"

    def connect(target):
        events.append(("connect", target))
        raise ConnectionRefusedError()

    def factory(family, kind):
        events.append((family, kind))
        return Box(settimeout=lambda value: events.append(("timeout", value)), connect=connect)

    def lookup(address):
        events.append(("lookup", address))
        return "02:00:00:00:00:07"

    app = selected(trees[WAKE], "_trigger_arp", "get_mac_from_arp", socket=sockets(factory),
                   platform=Box(system=lambda: "Linux"), _read_arp_linux=lookup,
                   _resolve_host_to_ip=lambda host, port: ip if host == "test.invalid" else None)
    default = app.get_mac_from_arp("test.invalid", 2222)
    skipped = app.get_mac_from_arp("test.invalid", 2222, trigger_first=False)
    missing = app.get_mac_from_arp("missing.invalid", 2222)
    return (default == skipped == "02:00:00:00:00:07" and missing is None
            and events == [("ipv4", "tcp"), ("timeout", 2), ("connect", (ip, 2222)),
                           ("lookup", ip), ("lookup", ip)])


def temporary_port(trees):
    events = []
    outcomes = iter((51515, None))

    @contextmanager
    def factory(family, kind):
        events.append((family, kind))
        number = next(outcomes)

        def bind(target):
            events.append(("bind", target))
            if number is None:
                raise OSError()

        def assigned():
            events.append("assigned")
            return ("127.0.0.1", number)

        try:
            yield Box(setsockopt=noop, bind=bind, getsockname=assigned)
        finally:
            events.append("closed")

    app = selected(trees[PORTS], "allocate_ephemeral_local_port", socket=sockets(factory))
    found = app.allocate_ephemeral_local_port()
    failed = app.allocate_ephemeral_local_port()
    attempt = [("ipv4", "tcp"), ("bind", ("127.0.0.1", 0))]
    return (found == 51515 and failed is None
            and events == attempt + ["assigned", "closed"] + attempt + ["closed"])


def preferred_port(trees):
    calls = []
    results = iter((111, 0, 111))

    @contextmanager
    def factory(family, kind):
        def connect(target):
            calls.append((family, kind, target))
            return next(results)
        yield Box(setsockopt=noop, connect_ex=connect)

    app = selected(trees[PORTS], "PortChecker.find_available_port", "PortChecker.is_port_available",
                   socket=sockets(factory))
    checker = Box(is_port_available=lambda *args: app.is_port_available(None, *args))
    first = app.find_available_port(checker, 49152)
    alternate = app.find_available_port(checker, 49152)
    return (first == 49152 and alternate == 49142 and
            calls == [("ipv4", "tcp", ("127.0.0.1", p)) for p in (49152, 49152, 49142)])


def wake_destination(trees):
    events = []

    def parse(family, address):
        events.append((family, address))
        try:
            return IPv4Address(address).packed
        except ValueError as exc:
            raise OSError() from exc

    @contextmanager
    def factory(family, kind):
        events.append((family, kind))
        yield Box(setsockopt=lambda *args: events.append(args),
                  sendto=lambda packet, target: events.append((packet, target)))

    app = selected(trees[WAKE], "_MAC_RE", "normalize_mac", "validate_mac", "_is_ipv4_literal",
                   "build_magic_packet", "send_wol", re=re, socket=sockets(factory, inet_pton=parse))
    address, mac = "192.0.2.255", "02-AA-BB-CC-DD-EE"
    sent = app.send_wol(mac, broadcast_ip=address)
    rejected = app.send_wol(mac, broadcast_ip="example.invalid")
    bad_mac = app.send_wol("invalid", broadcast_ip=address)
    packet = b"\xff" * 6 + bytes.fromhex("02aabbccddee") * 16
    return (sent == (True, "Magic packet sent.")
            and rejected == (False, "Invalid broadcast address.")
            and bad_mac == (False, "Invalid MAC address.")
            and events == [("ipv4", address), ("ipv4", "udp"), ("socket", "broadcast", 1),
                           (packet, (address, 9)), ("ipv4", "example.invalid")])


CASES = (
    ("ssh-bitwarden-release", bitwarden),
    ("ssh-plugin-get", plugin_get),
    ("ssh-update-redirect", update),
    ("ssh-windows-arp", windows_arp),
    ("ssh-windows-listeners", windows_ports),
    ("ssh-arp-trigger", arp_trigger),
    ("ssh-temporary-port", temporary_port),
    ("ssh-preferred-port", preferred_port),
    ("ssh-wake-destination", wake_destination),
)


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
