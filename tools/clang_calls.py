"""Resolve direct cross-unit C calls via libclang USRs for an explicitly selected release.

Optional filtered compilation database. No commands, implicit system includes or link step. Use a disposable
worker. Missing third-party headers mean that the resulting index is partial.
"""

import argparse
import hashlib
import json
import posixpath
import re
from collections import defaultdict
from pathlib import Path

from portal import core, inventory_git


def build_units(records, root, selected):
    """Treat a JSON compilation database as data. Never forward a command or unknown option."""
    units = {}
    base = str(root.resolve())

    def relative(folder, path):
        absolute = posixpath.normpath(posixpath.join(folder, path))
        core.require(absolute == base or absolute.startswith(base + '/'), 'Outside checkout')
        rel = posixpath.relpath(absolute, base)
        core.require(re.fullmatch(r'[a-zA-Z0-9_./-]+', rel), 'Unsupported source path')
        return rel

    core.require(type(records) is list and records, 'Expected compilation records')
    for rec in records:
        core.require(
            type(rec) is dict
            and type(rec.get('arguments')) is list
            and all(isinstance(a, str) for a in rec['arguments'])
            and isinstance(rec.get('directory'), str)
            and isinstance(rec.get('file'), str),
            'Use arguments-form compilation records',
        )
        folder = posixpath.join(base, rec['directory'])
        path = relative(folder, rec['file'])
        core.require(
            path in selected and path.endswith('.c') and path not in units,
            'Select one configuration per inventoried C unit',
        )
        opts = []
        args = iter(rec['arguments'][1:])
        found = False
        for arg in args:
            if arg in ('-c', '-g', '-fPIC', '-Wall', '-Wextra', '-Werror') or re.fullmatch(
                r'-O[0123s]', arg
            ):
                continue
            if arg == '-o':
                core.require(next(args, None) is not None, 'Missing output')
                continue
            if arg in ('-D', '-I', '-U'):
                arg += next(args, '')
            if re.fullmatch(r'-std=(gnu|c)(89|90|99|11|17|18|23)', arg) or re.fullmatch(
                r'-[DU][A-Za-z_]\w*(?:=\w+)?', arg
            ):
                opts.append(arg)
            elif arg.startswith('-I') and len(arg) > 2:
                opts.append('-I/source/' + relative(folder, arg[2:]))
            else:
                core.require(
                    not arg.startswith(('-', '@')) and not found and relative(folder, arg) == path,
                    'Unsupported build option',
                )
                found = True
        core.require(found, 'Missing source argument')
        units[path] = opts
    return units


def resolve(root, report, includes, project_dirs=(), defines=(), database=None):
    from clang import cindex as c

    rev = report['release']
    selected = {f['path'] for f in rev['files'] if f['language'] == 'c' and not f['skip']}
    raw_db = database.read_bytes() if database is not None else None
    commands = build_units(json.loads(raw_db), root, selected) if raw_db is not None else {}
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
                search = [str(Path(path).parent / hit[1])] if hit else []
                if hit:
                    search.extend(
                        str(Path(opt[len('-I/source/') :]) / hit[1])
                        for opts in commands.values()
                        for opt in opts
                        if opt.startswith('-I/source/')
                    )
                if not any(item in selected for item in search):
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
        if not filename.endswith('.c') or commands and filename[8:] not in commands:
            continue
        unit = index.parse(
            filename,
            args=[
                '-xc',
                '-std=c11',
                '-nostdinc',
                *flags,
                *commands.get(filename[8:], ()),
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
    result = {'commit': rev['commit'], 'errors': diagnostics, 'edges': sorted(edges)}
    if raw_db is not None:
        result.update(
            database_sha256=hashlib.sha256(raw_db).hexdigest(),
            selected=sorted(commands),
            omitted=sorted(p for p in selected if p.endswith('.c') and p not in commands),
            edges=sorted(e for e in edges if not diagnostics[e[0]] and not diagnostics[e[4]]),
        )
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('includes', nargs='+')
    parser.add_argument('--project-dir', action='append', default=[])
    parser.add_argument('--define', action='append', default=[])
    parser.add_argument('--database', type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            resolve(
                args.root,
                core.read(args.report),
                args.includes,
                args.project_dir,
                args.define,
                args.database,
            ),
            indent=2,
        )
    )
