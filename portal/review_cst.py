"""Optional qualified import evidence. No repository path or target import resolution."""

from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version

EXTRA = {
    **{
        "os." + k: ("process", "py.process.context")
        for k in "getpid getppid getuid geteuid getgid getegid getgroups getlogin getpgid getpgrp getsid".split()
    },
    **{"os." + k: ("process", "py.process.directory") for k in ("chdir", "fchdir")},
    **{
        "asyncio." + k: ("process", "py.process.task")
        for k in ("create_task", "ensure_future")
    },
    **{
        "socket." + k: ("network", "py.socket")
        for k in ("gethostname", "gethostbyname_ex")
    },
    **{
        "tempfile." + k: ("config", "py.config.temp")
        for k in ("gettempdir", "gettempdirb", "gettempprefix", "gettempprefixb")
    },
}


@lru_cache(maxsize=1)
def available():
    try:
        return version("libcst") == "1.10.0"
    except PackageNotFoundError:
        return False


@lru_cache(maxsize=16)
def imported_calls(text):
    if not available() or len(text) > 250000:
        return {}
    import libcst as c
    from libcst import metadata as m

    try:
        wrapper = m.MetadataWrapper(c.parse_module(text), unsafe_skip_copy=True)
        meta = wrapper.resolve_many([m.QualifiedNameProvider, m.PositionProvider])
        names = meta[m.QualifiedNameProvider]
        positions = meta[m.PositionProvider]
        result = {}
        for node in positions:
            if not isinstance(node, c.Call) or not isinstance(
                node.func, (c.Attribute, c.Name)
            ):
                continue
            value = names.get(node.func)
            values = value() if callable(value) else value
            if values and len(values) == 1:
                qualified = next(iter(values))
                if qualified.source == m.QualifiedNameSource.IMPORT:
                    start = positions[node].start
                    result[start.line, start.column + 1] = qualified.name
        return result
    except (c.ParserSyntaxError, RecursionError, ValueError, KeyError):
        return {}
