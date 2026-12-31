"""Resolve direct cross-unit C calls via libclang USRs for an explicitly selected release.

No compile database, build scripts, implicit system includes or link step. Use a disposable
worker. Missing third-party headers mean that the resulting index is partial.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from portal import core, inventory_git


def resolve(root, report, includes, project_dirs=(), defines=()):
    from clang import cindex as c

    rev = report['release']
    selected = {f['path'] for f in rev['files'] if f['language'] == 'c' and not f['skip']}
    files = {}
    for path, blob, raw, reason in inventory_git.selected_files(
        root, rev['commit'], (), selected.__contains__
    ):
        core.require(
            not reason and re.fullmatch(r'[\w./-]+', path) and '..' not in path.split('/'), 'Bad C path'
        )
        text = raw.decode('utf-8-sig')
        core.require(not re.search(r'__has_include|_Pragma|\?\?=|%:', text), 'Unsupported directives')
        # Confine preprocessing to the selected virtual quoted includes.
        lines = text.splitlines(keepends=True)
        for i, line in enumerate(lines):
            if re.match(r'^\s*#\s*(include|import|embed|pragma)', line):
                hit = re.fullmatch(r'\s*#\s*include\s*"([\w.-]+)"\s*', line)
                if re.fullmatch(r'\s*#\s*include\s*<[a-zA-Z0-9_/-]+\.h>\s*', line):
                    continue
                if not hit or str(Path(path).parent / hit[1]) not in selected:
                    lines[i] = '\n'
        files['/source/' + path] = ''.join(lines)
    core.require(
        includes and all(Path(d).is_absolute() and Path(d).is_dir() for d in includes),
        'Supply absolute trusted include directories',
    )
    core.require(
        all(re.fullmatch(r'[\w/-]+', d) and not d.startswith('/') for d in project_dirs),
        'Bad project directory',
    )
    core.require(all(re.fullmatch(r'\w+(?:=(?:\w+|"\w+"))?', d) for d in defines), 'Bad definition')
    flags = (
        ['-I' + d for d in includes]
        + ['-I/source/' + d for d in project_dirs]
        + ['-D' + d for d in defines]
    )
    index = c.Index.create()
    definitions = defaultdict(set)
    calls = []
    diagnostics = {}
    for filename in sorted(files):
        if not filename.endswith('.c'):
            continue
        unit = index.parse(
            filename,
            args=[
                '-xc',
                '-std=c11',
                '-nostdinc',
                *flags,
                '-ferror-limit=0',
                '-Wno-everything',
            ],
            unsaved_files=list(files.items()),
        )
        path = filename[8:]
        diagnostics[path] = sum(d.severity >= c.Diagnostic.Error for d in unit.diagnostics)
        for node in unit.cursor.get_children():
            if (
                node.kind != c.CursorKind.FUNCTION_DECL
                or not node.is_definition()
                or not node.location.file
                or node.location.file.name != filename
            ):
                continue
            if node.linkage == c.LinkageKind.EXTERNAL:
                definitions[node.get_usr()].add((path, node.location.line, node.spelling))
            for part in node.walk_preorder():
                if part.kind != c.CursorKind.CALL_EXPR:
                    continue
                target = part.referenced
                if (
                    target
                    and target.kind == c.CursorKind.FUNCTION_DECL
                    and target.location.file
                    and target.location.file.name.endswith('.h')
                ):
                    calls.append((path, part.location.line, part.location.column, target.get_usr()))
    edges = []
    for path, line, col, usr in calls:
        if len(definitions[usr]) == 1:
            dst, where, name = next(iter(definitions[usr]))
            if path != dst:
                edges.append([path, line, col, name, dst, where])
    return {'commit': rev['commit'], 'errors': diagnostics, 'edges': sorted(edges)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('includes', nargs='+')
    parser.add_argument('--project-dir', action='append', default=[])
    parser.add_argument('--define', action='append', default=[])
    args = parser.parse_args()
    print(
        json.dumps(
            resolve(args.root, core.read(args.report), args.includes, args.project_dir, args.define),
            indent=2,
        )
    )
