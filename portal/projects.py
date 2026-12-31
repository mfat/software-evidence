"""Data-driven project registration and exact Git snapshots. No target code runs."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import sleep
from urllib.error import URLError

from . import inventory_git as git, project_scan, refresh, project_identity as identity
from .language_adapters import EXTENSIONS
from .core import PROJECT, OID, encode, read, require, sha

SCHEMA = 'software-evidence/project/2'
EXCLUDE = {'test','tests','scripts','.venv','venv','node_modules','__pycache__'}
REPO = r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?/[a-zA-Z0-9_.-]{1,100}'



def _match(pattern, value):
    return isinstance(value,str) and re.fullmatch(pattern,value)


def _repo(value):
    require(_match(REPO,value) and value.split('/')[1] not in ('.','..')
            and not value.lower().endswith('.git'), 'Use a public GitHub owner/repository name')


def _tag(tag):
    refresh._ref(tag)
    require(not tag.startswith('-') and not tag.endswith('.') and
            all(not s.startswith('.') and not s.endswith('.lock') for s in tag.split('/')),
            'Invalid release tag')
    return tag


def pin(p):
    require(type(p) is dict and set(p)=={'id','repo','name','tag','commit','roots'},
            'Expected id, repo, name, tag, commit and roots')
    _repo(p['repo'])
    _tag(p['tag'])
    require(_match(PROJECT,p['id']) and _match(OID,p['commit']) and
            isinstance(p['name'],str) and p['name'].isprintable() and
            0<len(p['name'])<=90 and p['name'].strip()==p['name'], 'Invalid project identity')
    roots = p['roots']
    require(type(roots) is list and 1<=len(roots)<=64
            and all(isinstance(r,str) and len(r)<=255 and
                    (r=='.' or (r.isprintable() and '\\' not in r and ':' not in r and
                     all(part not in ('','.','..') for part in r.split('/')))) for r in roots)
            and roots==sorted(set(roots)) and ('.' not in roots or roots==['.']),
            'Use sorted unique relative source roots or ["."] for the repository')
    return p


def registry(directory):
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), 'Missing registry directory')
    projects = {}
    for f in sorted(directory.glob('*.json')):
        require(f.is_file() and not f.is_symlink() and f.stat().st_size<=32768,
                'Expected a small, regular project configuration')
        p = pin(read(f))
        require(f.name==p['id']+'.json' and p['id'] not in projects,'Project ID and filename must agree')
        projects[p['id']] = p
    require(projects, 'No projects registered. Use projects add first.')
    return projects


def _github(repo, endpoint):
    for attempt in range(3):
        try:
            return refresh.github(repo,endpoint)
        except (refresh._TransientError, URLError):
            if attempt==2:
                raise ValueError(f'GitHub unavailable for {repo}') from None
            sleep(2**attempt)


def _public(repo,get):
    _repo(repo)
    meta=get(repo,'')
    require(meta['private'] is False and meta['full_name'].casefold()==repo.casefold(),
            'Expected the named public GitHub repository')
    return meta['default_branch']


def local_tag(root, tag):
    tag=_tag(tag)
    raw=git._git(root,'show-ref','--hash','--verify','--','refs/tags/'+tag)
    obj=git._oid(raw.strip().decode('ascii'))
    return git._oid(git._git(root,'rev-parse','--verify',obj+'^{commit}').strip().decode('ascii'))


def register(repo, *, name=None, ident=None, tag=None, roots=None, local=None, get=_github):
    _repo(repo)
    base = repo.split('/')[1]
    if ident is None:
        ident = re.sub('[^a-z0-9]+','-',base.lower()).strip('-')
        if not ident or not ident[0].isalpha():
            ident = 'app-'+ident
    if local is None:
        _public(repo,get)
        if tag is None:
            try:
                tag=get(repo,'releases/latest')['tag_name']
            except refresh.NoRelease:
                raise ValueError('No GitHub release. Supply an explicit --tag.') from None
        commit=refresh._tag_commit(get,repo,_tag(tag))
    else:
        require(tag, 'Offline onboarding needs --tag')
        commit=local_tag(Path(local).resolve(),tag)
    return pin(dict(id=ident,repo=repo,name=name or base,tag=tag,commit=commit,
                    roots=sorted(roots or ['.'])))


def _snapshot(p,s):
    require(type(s) is dict and set(s)=={'branch','commit','latest_tag','latest_commit','checked_at'}
            and _match(OID,s['commit']) and isinstance(s['checked_at'],str)
            and datetime.fromisoformat(s['checked_at']).tzinfo is not None, 'Invalid branch snapshot')
    refresh._ref(s['branch'])
    if s['latest_tag'] is None:
        require(s['latest_commit'] is None, 'Unexpected latest commit')
    else:
        _tag(s['latest_tag'])
        require(_match(OID,s['latest_commit']) and (s['latest_tag']!=p['tag'] or
                s['latest_commit']==p['commit']), 'Inconsistent latest release')
    return s


def observe(p, local=None, get=_github):
    pin(p)
    repo=p['repo']
    latest=latest_commit=None
    if local is None:
        branch=_public(repo,get)
        require(refresh._tag_commit(get,repo,p['tag'])==p['commit'], 'Pinned tag moved')
        head=get(repo,'branches/'+refresh._ref(branch))['commit']['sha']
        try:
            latest=_tag(get(repo,'releases/latest')['tag_name'])
        except refresh.NoRelease:
            pass
        if latest:
            latest_commit=p['commit'] if latest==p['tag'] else refresh._tag_commit(get,repo,latest)
    else:
        root=Path(local).resolve()
        require(local_tag(root,p['tag'])==p['commit'],'Local release tag mismatch')
        branch='HEAD'
        head=git._git(root,'rev-parse','--verify','HEAD^{commit}').strip().decode('ascii')
    return _snapshot(p,dict(branch=branch,commit=head,latest_tag=latest,latest_commit=latest_commit,
                            checked_at=datetime.now(timezone.utc).isoformat(timespec='seconds')))


def _include(path, roots):
    return (path.endswith(EXTENSIONS) and not EXCLUDE.intersection(path.split('/')[:-1])
            and any(r=='.' or path==r or path.startswith(r+'/') for r in roots))


@contextmanager
def repository(p, snapshot, local=None):
    """Fetch two immutable Git objects without checking out a tree or reading submodules."""
    pin(p)
    _snapshot(p,snapshot)
    with release_repository(p,local,also=snapshot['commit']) as root:
        yield root


@contextmanager
def release_repository(p,local=None,*,also=None):
    """Read a release, optionally including a second, explicitly selected commit."""
    pin(p)
    commits={p['commit']}
    if also is not None:
        commits.add(git._oid(also))
    if local is not None:
        path=Path(local).resolve()
        require(local_tag(path,p['tag'])==p['commit'],'Local release tag mismatch')
        yield path
        return
    with TemporaryDirectory(prefix='evidence-project-') as tmp:
        root=Path(tmp)
        git._git(root,'init','--bare','--template=','--object-format=sha1','-q')
        git._git(root,'fetch','--depth=1','--no-tags','--no-recurse-submodules','--no-write-fetch-head',
                 '--no-auto-maintenance','https://github.com/'+p['repo']+'.git',
                 *sorted(commits),fetch=True)
        yield root


def revision(root,p,commit):
    roots=p['roots']
    files=git.selected_files(root,commit,() if roots==['.'] else roots,lambda path:_include(path,roots))
    return project_scan.scan(p['id'],commit,files)


def _changes(release, branch):
    left,right=({f['path']:f['blob'] for f in rev['files']} for rev in (release,branch))
    return dict(added=sorted(right.keys()-left.keys()), removed=sorted(left.keys()-right.keys()),
                modified=sorted(k for k in right.keys() & left.keys() if left[k]!=right[k]))


def assemble(p,s,release,branch,*,origin=None,environment=None):
    pin(p)
    _snapshot(p,s)
    for rev,commit in ((release,p['commit']),(branch,s['commit'])):
        project_scan.validate(p['id'],rev)
        require(rev['commit']==commit and all(_include(f['path'],p['roots']) for f in rev['files']),
                'Inventory outside the project scope')
    require(release['commit']!=branch['commit'] or release==branch, 'One commit has two inventories')
    return dict(schema=SCHEMA,project=p,snapshot=s,release=release,branch=branch,
                changes=_changes(release,branch),runtime='not_run',declaration='not_issued',
                scope=dict(extensions=list(EXTENSIONS),excluded_directories=sorted(EXCLUDE)),
                **identity.metadata(origin,s['checked_at'],environment=environment))


def validate(report):
    require(report.get('schema')==SCHEMA,'Use the generator version that produced this report')
    expected=assemble(report['project'],report['snapshot'],report['release'],report['branch'],
                      origin=report['origin'],environment=report['environment'])
    if 'review' in report:
        from . import review
        expected['review'] = review.validate(expected, report['review'])
    if 'source_path' in report:
        from . import project_paths
        expected['source_path'] = project_paths.validate(expected, report['source_path'])
    require(encode(expected)==encode(report),'Unexpected report data or change summary')
    return report


def collect(p,s,local=None,*,origin=None,selection=None,review_profile=None,artifacts=None):
    with repository(p,s,local) as root:
        release=revision(root,p,p['commit'])
        branch=release if p['commit']==s['commit'] else revision(root,p,s['commit'])
        report = assemble(p,s,release,branch,origin=origin)
        if review_profile is not None:
            from . import review
            report['review'] = review.collect(root, report, review_profile, artifacts)
        if selection is not None:
            from . import project_paths
            report['source_path'] = project_paths.collect(root, report, selection)
        return report


def verify(report,project,local=None,ident=None,*,checks=None,registration=None):
    validate(report)
    p,s=report['project'],report['snapshot']
    require(project==p['id'],'Wrong repository report')
    if checks is None:
        checks=identity.Verification(False)
        checks.digest(encode(report))
    checks.bind(report,registry=registration)
    result=dict(checks.summary,project=project,repo=p['repo'],git='match',runtime='not_run')
    if ident is None:
        review = report.get('review', {})
        replay=collect(p,s,local,origin=report['origin'],review_profile=review.get('profile'),
                       selection=report.get('source_path',{}).get('selection'))
        source_report=report
        if review:
            result['profile']='provided' if review.get('profile') else 'not_supplied'
        if review.get('artifacts'):
            # Only projects check with independent inputs can replay imported evidence.
            result['artifacts']='not_replayed'
            source_report=dict(report, review=dict(review, artifacts={}))
        if encode(source_report)!=encode(replay):
            checks.states['source_replay']='mismatch'
            raise ValueError('Report differs from Git')
        checks.states['source_replay']='match'
        return dict(result,release=report['release']['counts'],branch=report['branch']['counts'])
    for label in ('release','branch'):
        rev=report[label]
        call=next((c for c in rev['calls'] if c['id']==ident),None)
        if call is None:
            continue
        with repository(p,s,local) as root:
            regenerated=revision(root,p,rev['commit'])
        if call not in regenerated['calls']:
            checks.states['source_replay']='mismatch'
            raise ValueError('Source call differs from Git')
        checks.states['source_replay']='match'
        return dict(result,revision=label,commit=rev['commit'],call=call)
    raise ValueError('No matching call ID')
