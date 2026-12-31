"""Read selected source blobs at explicit commits. No checkout or application imports."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess


_MAX_SIZE = 4 * 1024 * 1024
_MAX_BYTES = 96 * 1024 * 1024
_MAX_FILES = 12000
_BATCH_BYTES = 8 * 1024 * 1024


def _oid(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("Inventory requires full lowercase Git object IDs")
    return value


def _git(directory, *args, stdin=b"", fetch=False):
    """Do not pass ambient Git options, SSH agents, cloud keys or CLI tokens."""
    git = shutil.which("git")
    if not git:
        raise ValueError("The source inventory requires Git")
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    env.update(LC_ALL="C", HOME=str(directory), GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_NOSYSTEM="1", GIT_CEILING_DIRECTORIES=str(directory.parent),
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https" if fetch else "",
               GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")
    try:
        return subprocess.run(
            [git, "--no-replace-objects", "--literal-pathspecs",
             "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false",
             "-c", "http.followRedirects=false", "-c", "credential.helper=",
             "-c", "fetch.fsckObjects=true", *args],
            cwd=directory, env=env, input=stdin, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, check=True, timeout=120 if fetch else 30).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError(f"Inventory Git {args[0]} failed") from None


def _commit(directory, commit):
    if _git(directory, "cat-file", "-t", _oid(commit)).strip() != b"commit":
        raise ValueError(f"Expected a commit for {commit}")


def _selected_entries(root, commit, roots, include):
    raw = _git(root, "ls-tree", "-rzl", "--full-tree", _oid(commit), "--", *roots)
    files = []
    for row in raw.split(b"\0"):
        if not row:
            continue
        header, name = row.split(b"\t", 1)
        mode, kind, oid, length = header.decode("ascii").split()
        path = name.decode("utf-8", "backslashreplace")
        if not include(path):
            continue
        reason = ""
        size = 0
        if not path.isprintable() or "\\" in path or any(p in {"", ".", ".."} for p in path.split("/")):
            reason = "Unsupported source path"
            path = ascii(path)[1:-1]
        elif kind != "blob" or mode not in ("100644", "100755"):
            reason = "Non-regular entry, including symlinks"
        elif not length.isdecimal():
            reason = "Blob size unavailable"
        else:
            size = int(length)
            if size > _MAX_SIZE:
                reason = "Source exceeds the 4 MiB file limit"
        files.append((path, _oid(oid), size, reason))
    return sorted(files)


def _read_batch(root, entries):
    query = b"".join(oid.encode() + b"\n" for _, oid, _, reason in entries if not reason)
    response = _git(root, "cat-file", "--batch", stdin=query) if query else b""
    start = 0
    for path, oid, size, reason in entries:
        if reason:
            yield path, oid, None, reason
            continue
        header = f"{oid} blob {size}\n".encode("ascii")
        if not response.startswith(header, start):
            raise ValueError(f"Git blob response mismatch for {path}")
        start += len(header)
        raw = response[start:start + size]
        start += size
        if response[start:start + 1] != b"\n":
            raise ValueError(f"Truncated Git blob for {path}")
        start += 1
        calculated = hashlib.sha1(f"blob {size}\0".encode("ascii") + raw, usedforsecurity=False).hexdigest()
        if calculated != oid:
            raise ValueError(f"Git blob identity mismatch for {path}")
        if b"\0" in raw:
            yield path, oid, None, "Binary content"
        elif raw.startswith(b"version https://git-lfs.github.com/spec/v1"):
            yield path, oid, None, "Git LFS pointer"
        else:
            yield path, oid, raw, ""
    if start != len(response):
        raise ValueError("Unexpected bytes after the Git inventory batch")


def selected_files(directory, commit, roots, include):
    """Use the same bounded object reader for caller-specified source paths."""
    root = Path(directory).resolve()
    _commit(root, commit)
    yield from _bounded_files(root, _selected_entries(root, commit, roots, include))


def _bounded_files(root, entries):
    batch = []
    batch_size = read_count = total = 0
    for path, oid, size, reason in entries:
        if not reason:
            if read_count >= _MAX_FILES:
                reason = "Inventory file count limit"
            elif total + size > _MAX_BYTES:
                reason = "Inventory total byte limit"
            else:
                read_count += 1
                total += size
        if batch and (len(batch) >= 256 or batch_size + size > _BATCH_BYTES):
            yield from _read_batch(root, batch)
            batch, batch_size = [], 0
        batch.append((path, oid, size, reason))
        if not reason:
            batch_size += size
    if batch:
        yield from _read_batch(root, batch)
