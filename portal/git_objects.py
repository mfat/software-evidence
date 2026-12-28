"""Read pinned Git objects from an existing local clone without a checkout."""

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess


_OID = re.compile(r"[0-9a-f]{40}")
_TAG = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,199}")
_MAX_SOURCE_BYTES = 8 * 1024 * 1024


def _row(check, state, detail):
    return {"check": check, "state": state, "detail": detail}


class _Unavailable(Exception):
    """Local evidence was not readable. Do not infer that the record is wrong."""


def _reader(directory: Path):
    git = shutil.which("git")
    if not git:
        raise _Unavailable("Git is not installed.")
    try:
        root = directory.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise _Unavailable("Clone directory is unavailable.") from None

    # Avoid inheriting another repository, replacement objects or network access.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0",
               GIT_CEILING_DIRECTORIES=str(root.parent), GIT_TERMINAL_PROMPT="0")

    def read(*args):
        try:
            return subprocess.run(
                [git, "--no-replace-objects", "--literal-pathspecs",
                 "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
                 *args],
                cwd=root, env=env, timeout=15, check=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
        except (OSError, subprocess.SubprocessError, ValueError):
            raise _Unavailable("Local Git data unavailable.") from None

    return read


def _check_tag(read, tag, commit):
    if not isinstance(tag, str) or not _TAG.fullmatch(tag):
        return _row("tag", "mismatch", "Expected a release tag.")
    ref = "refs/tags/" + tag
    try:
        read("check-ref-format", ref)
    except _Unavailable:
        return _row("tag", "mismatch", "Invalid release tag.")
    try:
        # Exact lookup avoids the branch fallback of a short revision name.
        oid = read("show-ref", "--hash", "--verify", "--", ref).strip().decode("ascii")
        peeled = read("rev-parse", "--verify", oid + "^{commit}").strip()
    except _Unavailable:
        return _row("tag", "incomplete", "Tag or target commit unavailable in this clone.")
    if peeled != commit.encode("ascii"):
        return _row("tag", "mismatch", "The tag resolves to a different commit.")
    return _row("tag", "match", "The release tag points to the recorded commit.")


def _check_source(read, commit, source, index):
    check = f"source[{index}]"
    if not isinstance(source, dict):
        return _row(check, "mismatch", "Malformed source reference.")
    path = source.get("path")
    lines = source.get("lines")
    oid = source.get("blob")
    if (not isinstance(path, str) or not path.isprintable() or "\\" in path
            or ":" in path or any(p in ("", ".", "..") for p in path.split("/"))):
        return _row(check, "mismatch", "Expected a repository-relative source path.")
    if not isinstance(oid, str) or not _OID.fullmatch(oid):
        return _row(check, "mismatch", "Expected a full SHA-1 Git blob ID.")
    if (not isinstance(lines, list) or len(lines) != 2
            or any(type(n) is not int for n in lines) or not 1 <= lines[0] <= lines[1]):
        return _row(check, "mismatch", "Expected a positive inclusive line range.")

    first, last = lines
    label = f"{path} L{first}–{last}"
    try:
        item = read("ls-tree", "-z", "--full-tree", commit, "--", path)
        if not item:
            return _row(check, "mismatch", f"{label} missing at the pinned commit.")
        metadata, _, filename = item.partition(b"\t")
        mode, kind, actual = metadata.split(b" ")
        if (mode not in (b"100644", b"100755") or kind != b"blob"
                or filename != path.encode("utf-8") + b"\x00"):
            return _row(check, "mismatch", f"{label} is not a regular file.")
        if actual != oid.encode("ascii"):
            return _row(check, "mismatch", f"{label} has a different blob ID.")
        if int(read("cat-file", "-s", oid)) > _MAX_SOURCE_BYTES:
            return _row(check, "incomplete", f"{label} exceeds the 8 MiB read limit.")
        data = read("cat-file", "blob", oid)
    except _Unavailable:
        return _row(check, "incomplete", f"Could not read local objects for {label}.")

    # Check the raw file, independently of any checkout filters or line endings.
    header = f"blob {len(data)}\0".encode("ascii")
    if hashlib.sha1(header + data, usedforsecurity=False).hexdigest() != oid:
        return _row(check, "mismatch", f"{label} contents disagree with the blob ID.")
    if b"\x00" in data:
        return _row(check, "mismatch", f"{label} points into binary data.")
    count = data.count(b"\n") + int(bool(data) and not data.endswith(b"\n"))
    if last > count:
        return _row(check, "mismatch", f"{label} exceeds the file's {count} lines.")
    if "excerpt" in source:
        excerpt = source["excerpt"]
        selected = b"\n".join(data.split(b"\n")[first - 1:last])
        if not isinstance(excerpt, str) or excerpt.encode("utf-8", "surrogatepass") != selected:
            return _row(check, "mismatch", f"{label} differs from the published excerpt.")
        return _row(check, "match", f"{label} blob, range and excerpt match.")
    return _row(check, "match", f"{label} blob and line range match.")


def verify_git(record: dict, directory: Path) -> list[dict[str, str]]:
    """Check source identity and optional excerpts, never the truth of a claim."""
    commit = record.get("commit")
    if not isinstance(commit, str) or not _OID.fullmatch(commit):
        return [_row("commit", "mismatch", "Expected a full SHA-1 Git commit ID.")]
    rows = []
    try:
        read = _reader(Path(directory))
        if read("rev-parse", "--show-object-format").strip() != b"sha1":
            return [_row("commit", "incomplete", "This version requires a SHA-1 repository.")]
        rows.append(_check_tag(read, record.get("tag"), commit))
        if read("cat-file", "-t", commit).strip() != b"commit":
            return rows + [_row("commit", "mismatch", "Recorded object is not a commit.")]
    except _Unavailable:
        return rows + [_row("commit", "incomplete",
                            "Provide a complete local Git clone with the pinned commit and tags.")]
    rows.append(_row("commit", "match", f"Found pinned commit {commit}."))
    sources = record.get("sources")
    if not isinstance(sources, list) or not sources:
        return rows + [_row("sources", "mismatch", "No source references to check.")]
    rows.extend(_check_source(read, commit, source, i) for i, source in enumerate(sources))
    return rows
