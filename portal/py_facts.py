"""Second-pass Python assertions for a subset of documented call shapes.

These facts describe the syntax at the call site. No values, source text, object
representations or paths enter the fact catalog. The scanner's local import
resolution is reused. There is no claim of runtime type or reachability.
"""
import ast

from .py_inventory import _Inventory, _name as _inventory_name


FACTS = {}


def _add(category, name, assertion, check, limit):
    FACTS[f"py.{category}.{name}"] = (category, assertion, check, limit)


_PROCESS = ("The call alone cannot show the command contents, what the child runs "
            "or whether the process started.")
_add("process", "shell-off", "The subprocess call explicitly passes shell=False.",
     "Inspect the shell keyword and confirm it is the literal False.", _PROCESS)
_add("process", "shell-on", "The subprocess call explicitly passes shell=True.",
     "Inspect the shell keyword and confirm it is the literal True.", _PROCESS)
_add("process", "pipes", "The subprocess call requests pipes for all three standard streams.",
     "Check that stdin, stdout and stderr each resolve to subprocess.PIPE.", _PROCESS)
_add("process", "discard", "The subprocess call redirects all three standard streams to the null device.",
     "Check that stdin, stdout and stderr each resolve to subprocess.DEVNULL.", _PROCESS)
_add("process", "checked-run", "The run call requests a timeout and an exception on a nonzero exit.",
     "Find check=True and a positive numeric timeout in the same subprocess.run call.", _PROCESS)
_add("process", "argv", "The subprocess call supplies a nonempty argument list or tuple and omits shell.",
     "Check the single positional list or tuple and the absence of a shell keyword or unpacked options.",
     "The executable itself could be a shell. Argument values and child behavior need separate review.")

_STORAGE = ("The call does not establish which storage backend handles the request, "
            "whether the operation succeeds or how long data persists.")
for _verb, _action in (("lookup", "retrieve"), ("store", "save"), ("delete", "remove")):
    _extra = " and a separate value argument" if _verb == "store" else ""
    _api = {"lookup":"get_password", "store":"set_password", "delete":"delete_password"}[_verb]
    _add("credentials", "keyring-" + _verb, f"The call asks the keyring API to {_action} a password.",
         f"Check keyring.{_api} for service and username arguments{_extra}.", _STORAGE)
_add("credentials", "omit-repr", "A credential field explicitly requests omission from generated dataclass text.",
     "Check the credential field declaration for dataclasses.field with the literal repr=False.",
     "Direct field access, custom formatting, logs and exported files remain separate.")

_NET = ("The call alone cannot identify a connected peer, confirm a successful "
        "operation or establish what data was exchanged.")
for _kind, _type, _family in (
        ("unix-stream", "Unix-domain", "AF_UNIX"),
        ("ipv4-stream", "IPv4", "AF_INET"),
        ("ipv6-stream", "IPv6", "AF_INET6")):
    _add("network", _kind, f"The socket constructor requests a {_type} stream socket.",
         f"Check the explicit socket.{_family} family and socket.SOCK_STREAM type.", _NET)
_add("network", "stream", "The call asks for a stream socket with the family supplied by a variable.",
     "Inspect the family variable and the explicit socket.SOCK_STREAM argument.",
     "Trace the variable to determine the actual address family. Socket creation does not imply a connection.")
_add("network", "address-bind", "The socket bind request specifies an address and a port.",
     "Look for one two-element tuple passed to bind on a socket created with socket.socket.", _NET)
_add("network", "connect-timeout", "The connection request supplies a host, a port and a timeout.",
     "Check socket.create_connection for a two-element address tuple and a positive numeric timeout.", _NET)
_add("network", "peek", "The receive call requests a one-byte peek.",
     "Check for the literal size 1 and the socket.MSG_PEEK flag in the same receive call.", _NET)
_IMPORT = ("Loading can run initialization code. The call does not show which file "
           "Python resolves, whether the module was already loaded or what the module does.")
_add("plugin", "literal", "The import request uses a fixed module name.",
     "Check that the sole argument to importlib.import_module is a nonempty string literal.", _IMPORT)
_add("plugin", "exec-module", "The module is passed to the loader’s execution method.",
     "Check that spec.loader.exec_module receives the module object as its sole argument.",
     "This marks a request to execute module code. The call does not validate its origin or show what ran.")


def _plain(call, count):
    return (isinstance(call, ast.Call) and len(call.args) == count and not call.keywords
            and not any(isinstance(arg, ast.Starred) for arg in call.args))


def _is(node, value):
    return isinstance(node, ast.Constant) and type(node.value) is type(value) and node.value == value


def _positive(node):
    return isinstance(node, ast.Constant) and type(node.value) in (int, float) and node.value > 0


def _name(node, aliases):
    """Only simple dotted references qualify as named operands."""
    base = node
    while isinstance(base, ast.Attribute):
        base = base.value
    return _inventory_name(node, aliases) if isinstance(base, ast.Name) else ""


def _ref(node, aliases):
    """Limit constant and import checks to bare names and attribute chains."""
    base = node
    while isinstance(base, ast.Attribute):
        base = base.value
    if isinstance(base, ast.Name) and base.id in aliases:
        return _inventory_name(node, aliases)
    return ""


def _pair(node):
    return isinstance(node, ast.Tuple) and len(node.elts) == 2 and not any(
        isinstance(x, ast.Starred) for x in node.elts)


def _process(call, symbol, aliases, kw):
    if (symbol not in {"subprocess.Popen", "subprocess.run", "subprocess.call",
                       "subprocess.check_call", "subprocess.check_output"}
            or _ref(call.func, aliases) != symbol or len(call.args) > 1
            or bool(call.args) == ("args" in kw)):
        return
    if "shell" in kw:
        if _is(kw["shell"], False):
            return "shell-off"
        if _is(kw["shell"], True):
            return "shell-on"
        return
    streams = {_ref(kw.get(k), aliases) for k in ("stdin", "stdout", "stderr")}
    if streams == {"subprocess.PIPE"}:
        return "pipes"
    if streams == {"subprocess.DEVNULL"}:
        return "discard"
    if symbol == "subprocess.run" and _is(kw.get("check"), True) and _positive(kw.get("timeout")):
        return "checked-run"
    if (call.args and isinstance(call.args[0], (ast.List, ast.Tuple)) and call.args[0].elts
            and not any(isinstance(x, ast.Starred) for x in call.args[0].elts)):
        return "argv"


def _credentials(call, symbol, aliases, kw):
    if symbol == "dataclasses.field" and _ref(call.func, aliases) == symbol and _is(kw.get("repr"), False):
        return "omit-repr"
    if call.keywords or not call.args:
        return
    if symbol in {"keyring.get_password", "keyring.set_password", "keyring.delete_password"}:
        if _ref(call.func, aliases) == symbol and len(call.args) == (3 if symbol == "keyring.set_password" else 2):
            return {"keyring.get_password":"keyring-lookup", "keyring.set_password":"keyring-store",
                    "keyring.delete_password":"keyring-delete"}[symbol]
        return
def _network(call, symbol, aliases, kw):
    args = call.args
    if symbol == "socket.socket" and _ref(call.func, aliases) == symbol:
        if (len(args) > 2 or set(kw) - {"family","type"}
                or len(args) + len(kw) != 2 or (args and "family" in kw)):
            return
        family = args[0] if args else kw["family"]
        kind = args[1] if len(args) == 2 else kw["type"]
        if _ref(kind, aliases) != "socket.SOCK_STREAM":
            return
        if isinstance(family, ast.Name) and family.id == "family":
            return "stream"
        return {"socket.AF_UNIX":"unix-stream", "socket.AF_INET":"ipv4-stream",
                "socket.AF_INET6":"ipv6-stream"}.get(_ref(family, aliases))
    if (symbol == "socket.create_connection" and _ref(call.func, aliases) == symbol
            and len(args) == 1 and _pair(args[0]) and _positive(kw.get("timeout"))):
        return "connect-timeout"
    if symbol == "socket.socket().bind" and _plain(call, 1) and _pair(args[0]):
        return "address-bind"
    if (symbol.endswith(".recv") and _plain(call, 2) and _is(args[0], 1)
            and _ref(args[1], aliases) == "socket.MSG_PEEK"):
        return "peek"
def _plugin(call, symbol, aliases, kw):
    if not _plain(call, 1):
        return
    arg = call.args[0]
    if (symbol == "spec.loader.exec_module" and _name(call.func, aliases) == symbol
            and isinstance(arg, ast.Name) and arg.id == "module"):
        return "exec-module"
    if symbol != "importlib.import_module" or _ref(call.func, aliases) != symbol:
        return
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value:
        return "literal"

_CHECKS = {"process": _process, "credentials": _credentials, "network": _network, "plugin": _plugin}


class _Check(_Inventory):
    def __init__(self, text, wanted, checks, extension):
        self.checks=checks
        super().__init__(text,extension)
        self.wanted = wanted
        self.result = {}

    def visit_Call(self, node):
        # The parent visitor appends the outer match before traversing arguments.
        index = len(self.rows)
        super().visit_Call(node)
        if index == len(self.rows) or any(isinstance(arg, ast.Starred) for arg in node.args):
            return
        row = self.rows[index]
        key = row["line"], row["column"], row["symbol"]
        if (key not in self.wanted or row["end"] != node.end_lineno
                or row["line"] != node.lineno or _inventory_name(node.func, self.aliases) != row["symbol"]):
            return
        if not all(self.wanted[key].get(k) == row[k] for k in ("end","category","rule")):
            return
        kw = {k.arg:k.value for k in node.keywords}
        if None in kw or len(kw) != len(node.keywords):
            return
        category = row["category"]
        suffix = self.checks[category](node, row["symbol"], self.aliases, kw)
        if suffix:
            self.result[key] = f"py.{category}.{suffix}"


def facts(text: str, calls: list[dict], *, checks=_CHECKS, extension=None) -> dict:
    """Return fact IDs keyed by the exact source location and resolved symbol."""
    wanted = {(r["line"],r["column"],r["symbol"]):r for r in calls if r["category"] in checks}
    if not wanted:
        return {}
    visitor = _Check(text, wanted,checks,extension)
    visitor.visit(ast.parse(text))
    return dict(sorted(visitor.result.items()))
