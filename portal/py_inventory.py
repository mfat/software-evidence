"""Python call-site inventory for documentation, with no imports from scanned code.

This is a syntax inventory. It sees calls inside inactive branches, cannot prove
runtime types, and does not follow values across files, callbacks or dynamic
dispatch. Attribute-name rules are deliberately narrow. They can miss wrappers
or match unrelated objects with similar methods. Every match needs context.
"""
import ast
import re


RULES = {
    "py.process.context": "Query process identity or group metadata.",
    "py.process.directory": "Change the current working directory.",
    "py.process.task": "Schedule an asynchronous task.",
    "py.config.temp": "Query the temporary file directory or naming defaults.",
    "py.open.read": "Open a file for reading.",
    "py.open.write": "Open a file in a mode that permits writing.",
    "py.open.dynamic": "Open a file with a computed mode. Verify the access direction.",
    "py.file.read": "Read file content, a descriptor or a directory listing.",
    "py.file.write": "Write a file or descriptor, or change a filesystem entry or its permissions.",
    "py.socket": "Use a socket or resolve a network address. Local IPC is included.",
    "py.http": "Use an HTTP client or open a URL.",
    "py.remote": "Use a remote file-transfer or SSH client API.",
    "py.process": "Start a process or submit a command through a process API.",
    "py.secret": "Read, store or delete a credential through a named credential API.",
    "py.secret.repr": "Exclude a named credential field from generated dataclass text.",
    "py.import": "Load a module or native library dynamically.",
    "py.plugin": "Invoke a plugin loading or activation hook.",
    "py.log": "Send a message to a logger. Message content and retention require review.",
    "py.clipboard": "Access a clipboard or request a copy or paste.",
    "py.config": "Read or update a settings store, configuration file or environment variable.",
    "py.terminal": "Feed a terminal or retrieve terminal text.",
}

# Fixed module names must match in full. Matching every method called 'run',
# 'connect' or 'store' would also include unrelated UI and model operations.
_KNOWN = {}
_REQUIRE_IMPORT = set()
_METADATA_APIS = (
    ("file-read", "py.file.read", "os", "stat lstat fstat statvfs fstatvfs access getcwd getcwdb fwalk"),
    ("file-read", "py.file.read", "os.path", "exists lexists isfile isdir islink getsize getmtime getatime getctime samefile"),
    ("file-read", "py.file.read", "glob", "glob iglob"),
    ("file-read", "py.file.read", "shutil", "which disk_usage"),
    ("file-write", "py.file.write", "shutil", "copyfileobj copymode copystat make_archive unpack_archive chown"),
    ("file-write", "py.file.write", "os", "utime fchmod fchown lchown ftruncate fsync fdatasync mkfifo removedirs renames"),
    ("network", "py.socket", "socket", "gethostbyaddr gethostbyname_ex getnameinfo getfqdn"),
)
for _category, _rule, _receiver, _methods in (
    *_METADATA_APIS,
    ("file-read", "py.file.read", "os", "read pread readv readlink listdir scandir walk"),
    ("file-write", "py.file.write", "os", "write pwrite writev unlink remove rename replace mkdir makedirs rmdir chmod chown truncate symlink link"),
    ("file-write", "py.file.write", "shutil", "copy copy2 copyfile copytree move rmtree"),
    ("file-write", "py.file.write", "tempfile", "mkdtemp mkstemp TemporaryDirectory TemporaryFile NamedTemporaryFile"),
    ("network", "py.socket", "socket", "socket socketpair create_connection create_server gethostbyname getaddrinfo"),
    ("network", "py.socket", "asyncio", "open_connection open_unix_connection start_server start_unix_server"),
    ("network", "py.http", "urllib.request", "urlopen urlretrieve"),
    ("network", "py.http", "http.client", "HTTPConnection HTTPSConnection"),
    ("network", "py.remote", "paramiko", "SSHClient Transport SFTPClient"),
    ("process", "py.process", "subprocess", "run Popen check_call check_output call getoutput getstatusoutput"),
    ("process", "py.process", "asyncio", "create_subprocess_shell create_subprocess_exec"),
    ("process", "py.process", "os", "system popen fork startfile posix_spawn posix_spawnp execl execle execlp execlpe execv execve execvp execvpe spawnl spawnle spawnlp spawnlpe spawnv spawnve spawnvp spawnvpe"),
    ("credentials", "py.secret", "keyring", "get_credential get_password set_password delete_password"),
    ("credentials", "py.secret", "getpass", "getpass"),
    ("plugin", "py.import", "importlib", "import_module reload"),
    ("plugin", "py.import", "ctypes", "CDLL PyDLL WinDLL LoadLibrary"),
    ("plugin", "py.import", "runpy", "run_module run_path"),
    ("config", "py.config", "os", "getenv putenv unsetenv"),
    ("config", "py.config", "os.environ", "get pop setdefault update"),
    ("config", "py.config", "sqlite3", "connect"),
    ("config", "py.config", "gi.repository.Gio.Settings", "new new_with_path new_full"),
    ("process", "py.process", "gi.repository.GLib", "spawn_async spawn_sync spawn_command_line_async spawn_command_line_sync"),
    ("process", "py.process", "gi.repository.Gio.Subprocess", "new newv"),
):
    for _method in _methods.split():
        _KNOWN[_receiver + "." + _method] = (_category, _rule)
        if (_category, _rule, _receiver, _methods) in _METADATA_APIS:
            _REQUIRE_IMPORT.add(_receiver + "." + _method)


def _name(node, aliases):
    """Resolve dotted identifiers only, never include argument values."""
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        parent = _name(node.value, aliases)
        return parent + "." + node.attr if parent else ""
    if isinstance(node, ast.Call):
        parent = _name(node.func, aliases)
        return parent + "()" if parent else ""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _name(node.left, aliases)  # pathlib's / operator
    return ""


def _arg(call, index, key):
    if len(call.args) > index:
        return call.args[index]
    return next((a.value for a in call.keywords if a.arg == key), None)


def _open_mode(call, symbol, aliases):
    descriptor = symbol == "os.open"
    mode = _arg(call, 1 if symbol in {"open", "builtins.open", "io.open", "os.open", "os.fdopen"}
                else 0, "flags" if descriptor else "mode")
    if descriptor:
        names = {_name(node, aliases) for node in ast.walk(mode)} if mode else set()
        if names & {"os.O_WRONLY", "os.O_RDWR", "os.O_CREAT", "os.O_TRUNC", "os.O_APPEND"}:
            return "file-write", "py.open.write"
        if "os.O_RDONLY" in names:
            return "file-read", "py.open.read"
    elif mode is None and not (any(k.arg is None for k in call.keywords)
                              or any(isinstance(a, ast.Starred) for a in call.args)):
        return "file-read", "py.open.read"
    elif isinstance(mode, ast.Constant) and isinstance(mode.value, str):
        if set(mode.value) & set("wax+"):
            return "file-write", "py.open.write"
        if "r" in mode.value:
            return "file-read", "py.open.read"
    # Keep unknown modes visible instead of inferring read-only behavior.
    return "file-open", "py.open.dynamic"


def _identify(call, symbol, aliases, field):
    if symbol in _KNOWN:
        return _KNOWN[symbol]
    owner, _, method = symbol.rpartition(".")
    receiver = owner.rsplit(".", 1)[-1].lower().lstrip("_")
    if symbol in {"open", "builtins.open", "io.open", "os.open", "os.fdopen"} or (
            method == "open" and (receiver.endswith("path") or owner.startswith("pathlib."))):
        return _open_mode(call, symbol, aliases)
    if method in {"read_text", "read_bytes"} and owner:
        return "file-read", "py.file.read"
    if method in {"write_text", "write_bytes", "unlink", "mkdir", "rmdir", "chmod", "symlink_to"} and owner:
        return "file-write", "py.file.write"
    if method in {"request", "get", "post", "put", "delete", "patch", "head", "stream"} and (
            owner in {"requests", "requests.api", "httpx", "requests.Session()", "httpx.Client()",
                      "httpx.AsyncClient()", "aiohttp.ClientSession()"}):
        return "network", "py.http"
    if method in {"connect", "connect_ex", "bind", "listen", "accept", "send", "sendall",
                  "sendto", "recv", "recvfrom"} and (receiver in {"sock", "socket", "socket()",
                  "listener", "transport"} or receiver.endswith(("_socket", "_sock", "_listener"))):
        return "network", "py.socket"
    if receiver in {"sftp", "sftp_client", "ssh_client"} and method in {
            "connect", "put", "get", "open", "exec_command", "open_sftp", "invoke_shell"}:
        return "network", "py.remote"
    if method in {"spawn_async", "spawn_sync", "spawnv", "spawn_with_fds_async"} and owner:
        return "process", "py.process"
    if symbol == "dataclasses.field" and field.lstrip("_") in {
            "secret", "password", "passphrase", "private_key", "token"} and any(
            k.arg == "repr" and isinstance(k.value, ast.Constant) and k.value.value is False
            for k in call.keywords):
        return "credentials", "py.secret.repr"
    if receiver == "secret" and method.startswith(("password_store","password_lookup","password_clear")):
        return "credentials", "py.secret"
    if symbol in {"__import__", "builtins.__import__"} or method == "exec_module":
        return "plugin", "py.import"
    if method.lstrip("_") in {"load_plugin", "load_plugins", "activate_plugin", "enable_plugin"}:
        return "plugin", "py.plugin"
    if method in {"debug", "info", "warning", "warn", "error", "critical", "exception", "log"} and (
            receiver in {"log", "logging", "logger", "getlogger()"} or receiver.endswith("_logger")):
        return "logging", "py.log"
    if method in {"get_clipboard", "get_primary_clipboard", "copy_clipboard", "copy_clipboard_format",
                  "paste_clipboard", "paste_primary"} or ("clipboard" in receiver and method in {
                      "set", "set_text", "set_content", "read_async", "read_text_async", "get_text"}):
        return "clipboard", "py.clipboard"
    if method in {"feed", "feed_child", "get_text", "get_text_range", "get_text_selected",
                  "paste_text"} and receiver in {"terminal", "term", "vte", "terminal()", "vte_terminal"}:
        return "terminal", "py.terminal"
    if (method.lstrip("_") in {"load_config", "save_config", "read_config", "write_config",
                              "load_settings", "save_settings"}
            or (receiver in {"settings", "gsettings"} and method.startswith(("get_", "set_")))):
        return "config", "py.config"
    return None


class _Inventory(ast.NodeVisitor):
    def __init__(self, text, extension=None):
        self.extension=extension
        self.lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self.imported = set()
        self.aliases = {}
        self.scope = []
        self.rows = []
        self.fields = {}

    def visit_Import(self, node):
        for name in node.names:
            base = name.name.split(".", 1)[0]
            self.imported.add(name.asname or base)
            self.aliases[name.asname or base] = name.name if name.asname else base

    def visit_ImportFrom(self, node):
        for name in node.names:
            if name.name != "*":
                self.imported.add(name.asname or name.name)
                self.aliases[name.asname or name.name] = "." * node.level + (node.module or "") + "." + name.name

    def _scope(self, node, parameters=()):
        imports = self.imported
        self.imported = imports.difference(parameters)
        previous = self.aliases
        self.aliases = previous.copy()
        self.scope.append(node.name)
        for name in parameters:
            self.aliases[name] = "" if name == "open" or name in previous else name
        for stmt in node.body:
            self.visit(stmt)
        self.scope.pop()
        self.imported = imports
        self.aliases = previous
        self.aliases[node.name] = "" if node.name == "open" or node.name in previous else node.name

    def visit_ClassDef(self, node):
        for item in node.decorator_list + node.bases + node.keywords:
            self.visit(item)
        self._scope(node)

    def visit_FunctionDef(self, node):
        for decorator in node.decorator_list:
            self.visit(decorator)
        self.visit(node.args)
        if node.returns:
            self.visit(node.returns)
        args = node.args
        params = args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]
        self._scope(node, [a.arg for a in params if a])

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and isinstance(node.value, ast.Call):
            self.fields[node.value] = node.target.id
        self.generic_visit(node)
        if node.value is not None:
            self._bind(node.target, node.value)

    def visit_Assign(self, node):
        self.generic_visit(node)
        for target in node.targets:
            self._bind(target, node.value)

    def _bind(self, target, value):
        if not isinstance(target, ast.Name):
            return
        name = target.id
        self.imported.discard(name)
        symbol = _name(value, self.aliases)
        if symbol in _KNOWN or symbol in {"open", "builtins.open", "io.open"} or symbol.startswith((
                "pathlib.Path(", "logging.getLogger(", "socket.socket(", "requests.Session(",
                "httpx.Client(", "httpx.AsyncClient(", "aiohttp.ClientSession(")):
            self.aliases[name] = symbol
        elif name in self.aliases or name == "open":
            self.aliases[name] = ""

    def visit_Call(self, node):
        symbol = _name(node.func, self.aliases)
        if symbol in _REQUIRE_IMPORT and _name(node.func, {}).partition(".")[0] not in self.imported:
            symbol = ""
        rule = _identify(node, symbol, self.aliases, self.fields.get(node, "")) if symbol else None
        if not rule and hasattr(self, "cst") and isinstance(node.func,(ast.Name,ast.Attribute)):
            short = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            if short in self.candidates:
                prefix = self.lines[node.lineno-1].encode("utf-8")[:node.col_offset]
                key = node.lineno, len(prefix.decode("utf-8"))+1
                qualified = self.cst.imported_calls(self.source).get(key)
                rule = self.cst.EXTRA.get(qualified) or _KNOWN.get(qualified)
                if rule:
                    symbol = qualified
        if not rule and symbol and self.extension:
            rule=self.extension(node,symbol,self.aliases)
        if rule:
            # Python's AST uses UTF-8 byte offsets. Readers expect character columns.
            prefix = self.lines[node.lineno - 1].encode("utf-8")[:node.col_offset]
            self.rows.append(dict(line=node.lineno, end=node.end_lineno,
                                  column=len(prefix.decode("utf-8")) + 1, symbol=symbol,
                                  category=rule[0], function=".".join(self.scope) or "<module>",
                                  rule=rule[1]))
        self.generic_visit(node)


def scan(path: str, text: str, *, extension=None) -> list[dict]:
    """Parse a Python file without importing it. Syntax errors propagate to the caller."""
    tree = ast.parse(text, filename=path)
    visitor = _Inventory(text,extension)
    if extension is None:
        from . import review_cst
        visitor.source = text
        visitor.cst = review_cst
        visitor.candidates = {k.rsplit(".",1)[-1] for k in review_cst.EXTRA}
        for n in ast.walk(tree):
            if isinstance(n,ast.ImportFrom) and not n.level:
                for a in n.names:
                    full = n.module + "." + a.name
                    if full in _KNOWN or full in review_cst.EXTRA:
                        visitor.candidates.add(a.asname or a.name)
            elif isinstance(n,ast.Import):
                for a in n.names:
                    if a.asname:
                        visitor.candidates.update(k.rsplit(".",1)[-1] for k in _KNOWN
                                                  if k.startswith(a.name+"."))
    visitor.visit(tree)
    return sorted(visitor.rows, key=lambda r: (r["line"], r["column"], r["end"], r["symbol"]))
