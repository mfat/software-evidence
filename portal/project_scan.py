"""Deterministic source-only inventory for a configured project.

The Git reader supplies the selected blobs. This module never imports a target
module or runs a compiler. An observation describes only an argument pattern.
"""
import hashlib
import re
import warnings

from . import c_facts, c_inventory, py_inventory
from .language_adapters import LANGUAGES, adapter
from .core import DIGEST, OID, PROJECT, encode, require, sha

_FACTS = {name: lang.facts for name, lang in LANGUAGES.items()}
# Only use assertions that describe public APIs. A project with its own helper
# of the same name as one in a reference application cannot inherit its claims.
_SUBPROCESS = {'subprocess.' + name for name in ('run', 'Popen', 'call', 'check_call', 'check_output')}
_PORTABLE = {
    **{'py.process.' + key: _SUBPROCESS for key in ('shell-off','shell-on','pipes','discard','argv')},
    'py.process.checked-run': {'subprocess.run'},
    'py.credentials.omit-repr': {'dataclasses.field'},
    'py.credentials.keyring-lookup': {'keyring.get_password'},
    'py.credentials.keyring-store': {'keyring.set_password'},
    'py.credentials.keyring-delete': {'keyring.delete_password'},
    **{'py.network.' + key: {'socket.socket'}
       for key in ('ipv4-stream','ipv6-stream','unix-stream','stream')},
    'py.network.address-bind': {'socket.socket().bind'},
    'py.network.connect-timeout': {'socket.create_connection'},
    'py.plugin.literal': {'importlib.import_module'},
    **{key: {'fopen'} for key in c_facts.FOPEN_FACTS},
    'c.process.probe': {'kill'},
    'c.socket.ipv4': {'socket'},
    'c.socket.listen': {'g_socket_listener_add_address'},
    'c.socket.connect': {'g_socket_client_connect'},
    'c.bus.session': {'g_bus_get_sync'},
    'c.plugin.python': {'peas_engine_enable_loader'},
    'c.plugin.paths': {'peas_engine_add_search_path'},
    'c.plugin.load': {'peas_engine_load_plugin'},
    'c.plugin.unload': {'peas_engine_unload_plugin'},
}
# Keep the portable report's accepted vocabulary independent of project metadata.
_CATEGORIES = {
    key: category for category, keys in {
        'file-read': 'py.open.read py.file.read c.open.read',
        'file-write': 'py.open.write py.file.write c.open.write',
        'file-open': 'py.open.dynamic c.open.dynamic',
        'network': 'py.http py.socket py.remote', 'process': 'py.process py.process.context py.process.directory py.process.task',
        'credentials': 'py.secret py.secret.repr', 'plugin': 'py.plugin py.import',
        'logging': 'py.log', 'clipboard': 'py.clipboard', 'config': 'py.config py.config.temp',
        'terminal': 'py.terminal',
    }.items() for key in keys.split()
}
_CATEGORIES.update({rule: category for category, rule in c_inventory._CALLS.values()})
_CATEGORIES.update(LANGUAGES['javascript'].inventory.RULES)
_UNREAD = {
    'Unsupported source path', 'Non-regular entry, including symlinks', 'Blob size unavailable',
    'Source exceeds the 4 MiB file limit', 'Inventory file count limit',
    'Inventory total byte limit', 'Binary content', 'Git LFS pointer',
}
_UNPARSED = {'Tree-sitter unavailable','Unsupported carriage-return line endings', 'Cannot decode as UTF-8',
             'Parser could not read this file'}
_FILE_KEYS = {'path','blob','language','sha256','skip'}
_CALL_KEYS = {'id','path','blob','language','line','end','column','symbol','function',
              'category','rule','span_sha256','observation'}


def _matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value)


def _language(path):
    require(isinstance(path,str) and adapter(path) is not None and path.isprintable()
            and not any(p in ('','.','..') for p in path.split('/')), 'Invalid source path')
    return adapter(path).name


def _observation(language, row, fact):
    if row['symbol'] not in _PORTABLE.get(fact, ()):
        return None
    topic, claim, method, limit = _FACTS[language][fact]
    require(topic==row['category'], 'Mismatched source check')
    return dict(id=fact,claim=claim,method=method,limit=limit)


def _identity(project, commit, row):
    fields = {k: v for k,v in row.items() if k!='id'}
    return sha(encode(dict(project=project,commit=commit,**fields)))


def _totals(files, calls):
    skipped = sum(f['skip'] is not None for f in files)
    matched = sum(c['observation'] is not None for c in calls)
    return dict(files=len(files),read=len(files)-skipped,skipped=skipped,
                calls=len(calls),matched=matched,unresolved=len(calls)-matched)


def _parse(project, commit, file, source):
    if b'\r' in source.replace(b'\r\n',b''):
        file['skip'] = 'Unsupported carriage-return line endings'
        return []
    language = file['language']
    try:
        text = source.decode('utf-8-sig')
        # Parser diagnostics can include private literals or arbitrary filenames.
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            rows, facts = LANGUAGES[language].scan(text,file['path'])
    except ImportError:
        file['skip']='Tree-sitter unavailable'
        return []
    except UnicodeDecodeError:
        file['skip'] = 'Cannot decode as UTF-8'
        return []
    except (SyntaxError, RecursionError, ValueError, OverflowError):
        file['skip'] = 'Parser could not read this file'
        return []
    lines = source.split(b'\n')
    # Several calls can share one large physical line in generated sources.
    spans = {}
    for row in rows:
        fact = facts.get((row['line'],row['column'],row['symbol']))
        require(1 <= row['line'] <= row['end'] <= len(lines), 'Invalid source range')
        bounds = (row['line'],row['end'])
        if bounds not in spans:
            spans[bounds] = sha(b'\n'.join(lines[row['line']-1:row['end']]))
        row.update(path=file['path'],blob=file['blob'],language=language,
                   span_sha256=spans[bounds],observation=_observation(language,row,fact))
        row['id'] = _identity(project,commit,row)
    return rows


def _position(row):
    return row['path'],row['line'],row['column'],row['end'],row['symbol']


def scan(project, commit, entries):
    """Accept (path, Git blob ID, bytes or None, skip reason) from the bounded reader."""
    files, calls = [], []
    for path,blob,source,skip in entries:
        file = dict(path=path,blob=blob,language=_language(path),sha256=None,skip=skip or None)
        files.append(file)
        if skip:
            require(source is None and skip in _UNREAD, 'Unexpected skipped entry')
            continue
        require(isinstance(source,bytes), 'Missing source bytes')
        oid = hashlib.sha1(f'blob {len(source)}\0'.encode()+source,usedforsecurity=False).hexdigest()
        require(oid==blob, 'Git blob identity mismatch')
        if b'\0' in source:
            file['skip'] = 'Binary content'
        elif source.startswith(b'version https://git-lfs.github.com/spec/v1'):
            file['skip'] = 'Git LFS pointer'
        else:
            file['sha256'] = sha(source)
            calls.extend(_parse(project,commit,file,source))
    files.sort(key=lambda f:f['path'])
    calls.sort(key=_position)
    result = dict(commit=commit,files=files,calls=calls,counts=_totals(files,calls))
    validate(project,result)
    return result


def _valid_names(row):
    function, symbol = row['function'], row['symbol']
    if not isinstance(function,str) or not isinstance(symbol,str):
        return False
    if row['language'] in ('javascript','typescript'):
        parser=LANGUAGES[row['language']].inventory
        return (function=='<module>' or parser.valid(function)) and parser.API.get(symbol)==(row['category'],row['rule'])
    if row['language']=='c':
        if not function.isidentifier():
            return False
        if symbol in c_inventory._OPEN:
            return row['rule'].startswith('c.open.')
        return c_inventory._CALLS.get(symbol)==(row['category'],row['rule'])
    if function!='<module>' and not all(p.isidentifier() for p in function.split('.')):
        return False
    if symbol in py_inventory._KNOWN:
        return py_inventory._KNOWN[symbol]==(row['category'],row['rule'])
    return all(p.isidentifier() for p in symbol.lstrip('.').replace('()','').split('.'))


def validate(project, revision):
    """Check report structure and derived fields. Replay with Git to verify source bytes."""
    require(_matches(PROJECT,project) and type(revision) is dict
            and revision.keys()=={'commit','files','calls','counts'}
            and _matches(OID,revision['commit']) and type(revision['files']) is list
            and type(revision['calls']) is list, 'Invalid source revision')
    files, calls = revision['files'], revision['calls']
    by_path, digests = {}, {}
    for file in files:
        require(type(file) is dict and file.keys()==_FILE_KEYS, 'Invalid file record')
        path, skip = file['path'], file['skip']
        require(file['language']==_language(path) and path not in by_path
                and _matches(OID,file['blob']) and (skip is None or isinstance(skip,str))
                and ('\\' not in path or skip=='Unsupported source path')
                and ((skip in _UNREAD and file['sha256'] is None)
                     or ((skip is None or skip in _UNPARSED) and _matches(DIGEST,file['sha256']))),
                'Invalid source file')
        if file['sha256'] is not None:
            require(digests.setdefault(file['blob'],file['sha256'])==file['sha256'],
                    'One Git blob has different source digests')
        by_path[path] = file
    require(list(by_path)==sorted(by_path), 'Noncanonical file order')
    last, spans = None, {}
    for row in calls:
        require(type(row) is dict and row.keys()==_CALL_KEYS and isinstance(row['path'],str),
                'Invalid call record')
        file = by_path.get(row['path'])
        require(file and not file['skip'] and row['blob']==file['blob']
                and row['language']==file['language'] and _matches(DIGEST,row['span_sha256'])
                and all(type(row[k]) is int and row[k]>0 for k in ('line','end','column'))
                and row['line']<=row['end'], 'Invalid source binding')
        span = row['blob'],row['line'],row['end']
        require(spans.setdefault(span,row['span_sha256'])==row['span_sha256'],
                'One source range has different digests')
        language, rule = row['language'], row['rule']
        require(isinstance(rule,str) and rule in LANGUAGES[language].inventory.RULES and rule in _CATEGORIES
                and _CATEGORIES[rule]==row['category'] and _valid_names(row), 'Invalid source rule')
        position = _position(row)
        require(last is None or position>last, 'Duplicate or out-of-order source call')
        last = position
        obs = row['observation']
        if obs is not None:
            require(type(obs) is dict and isinstance(obs.get('id'),str)
                    and obs['id'] in _FACTS[language]
                    and obs==_observation(language,row,obs['id']), 'Invalid source observation')
        require(row['id']==_identity(project,revision['commit'],row), 'Source call identity mismatch')
    require(encode(revision['counts'])==encode(_totals(files,calls)), 'Source counts disagree')
