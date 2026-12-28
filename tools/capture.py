"""Capture one source reference from a local release tag as JSON."""

import argparse
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from portal import git_objects


def line_range(value):
    if re.fullmatch(r"[1-9][0-9]{0,9}:[1-9][0-9]{0,9}", value):
        first, last = map(int, value.split(":"))
        if first <= last:
            return [first, last]
    raise argparse.ArgumentTypeError("use positive inclusive line numbers, e.g. 10:20")


def capture(args):
    if not git_objects._TAG.fullmatch(args.tag):
        raise ValueError("Expected a release tag.")
    if (not args.path.isprintable() or "\\" in args.path or ":" in args.path
            or any(p in ("", ".", "..") for p in args.path.split("/"))):
        raise ValueError("Expected a repository-relative file path.")
    if not args.explain.strip() or not args.explain.isprintable():
        raise ValueError("Provide a single-line explanation.")

    read = git_objects._reader(args.git)
    if read("rev-parse", "--show-object-format").strip() != b"sha1":
        raise ValueError("This version requires a SHA-1 repository.")
    ref = "refs/tags/" + args.tag
    try:
        read("check-ref-format", ref)
        tag_oid = read("show-ref", "--hash", "--verify", "--", ref).strip().decode("ascii")
        commit = read("rev-parse", "--verify", tag_oid + "^{commit}").strip().decode("ascii")
    except git_objects._Unavailable:
        raise ValueError("Release tag or target commit unavailable in this clone.") from None
    try:
        blob = read("rev-parse", "--verify", commit + ":" + args.path).strip().decode("ascii")
    except git_objects._Unavailable:
        raise ValueError("File unavailable at the tagged commit.") from None

    # Check mode, literal path, size, blob identity and line bounds before extracting.
    source = dict(kind=args.kind, path=args.path, lines=args.lines, blob=blob, explain=args.explain)
    record = dict(tag=args.tag, commit=commit, sources=[source])
    for row in git_objects.verify_git(record, args.git):
        if row["state"] != "match":
            raise ValueError(row["detail"])
    first, last = args.lines
    selected = read("cat-file", "blob", blob).split(b"\n")[first - 1:last]
    try:
        source["excerpt"] = b"\n".join(selected).decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("Selected lines must be UTF-8 text.") from None
    return commit, source


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--git", type=Path, required=True, help="local Git repository root")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--path", required=True, help="literal path relative to the repository root")
    parser.add_argument("--lines", type=line_range, required=True, metavar="FIRST:LAST")
    parser.add_argument("--kind", required=True, choices=("code", "test", "guide", "settings"))
    parser.add_argument("--explain", required=True)
    args = parser.parse_args()
    try:
        commit, source = capture(args)
    except (ValueError, git_objects._Unavailable) as exc:
        parser.error(str(exc))
    print(commit, file=sys.stderr)
    print(json.dumps(source, indent=2))


if __name__ == "__main__":
    main()
