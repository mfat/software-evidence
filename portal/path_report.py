"""Bind a Python source question and its citations to one immutable Git tree."""
from urllib.parse import quote

from . import inventory_git, project_identity, projects, py_paths
from .core import require, sha

LIMITS = ('Source only. The answer concerns this parameter and argument under the limited '
          'Python model. It cannot show execution, disclosure, safety or the absence of other paths.')


def report(directory, repo, commit, root, query):
    """Read only a single root. The scanner never sees the case ID, Git or other roots."""
    projects._repo(repo)
    require(isinstance(root, str) and root.isprintable() and '\\' not in root and
            (root == '.' or all(p not in ('', '.', '..') for p in root.split('/'))),
            'Use one relative source directory')
    prefix = '' if root == '.' else root + '/'
    files = {}
    for name, _, raw, skip in inventory_git.selected_files(
            directory, commit, (root,) if prefix else (), lambda p: p.endswith('.py')):
        require(not skip and name.startswith(prefix), 'Incomplete Python source tree')
        files[name[len(prefix):]] = raw
    answer = py_paths.trace(files, query)

    def link(location):
        file, line, _, _ = location
        require(file in files, 'Citation outside the source root')
        return f'https://github.com/{repo}/blob/{commit}/{quote(prefix + file)}#L{line}'

    links = dict(source=link(query['source']), use=link(query['use']),
                 imports=[link(p) for p in answer['imports']],
                 path=[link(step[1:]) for step in answer['path']],
                 boundary=link(answer['boundary']) if answer['boundary'] else None)
    return dict(schema='software-evidence/python-path/1', repo=repo, commit=commit, root=root,
                tracer_sha256=project_identity._digest(('py_paths.py', 'path_report.py', 'inventory_git.py')),
                files={name: sha(raw) for name, raw in sorted(files.items())},
                query=query, answer=answer, links=links, limits=LIMITS)


def coordinates(record):
    """Keep raw code excerpts private outside the fixed, synthetic benchmark."""
    answer = record['answer']
    return dict(record, schema='software-evidence/python-path-locations/1',
                answer=dict(answer, imports=[p[:3] for p in answer['imports']],
                            path=[step[:4] for step in answer['path']],
                            boundary=answer['boundary'][:3] if answer['boundary'] else None))
