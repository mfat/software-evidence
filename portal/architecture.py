"""Static call-site coverage. This module never imports or executes target code."""
from pathlib import Path
from urllib.parse import quote
import base64
import hashlib
import re

from . import curated_c as c_inventory, curated_py as py_inventory, generated
from .core import DATA, OID, encode, read, require, sha
from .curated_git import repositories, source_files

HERE = Path(__file__).parent
RULES = {**py_inventory.RULES, **c_inventory.RULES}
CATEGORIES = {
    'file-open': 'Files · unresolved access mode',
    'file-read': 'Files and streams · reads', 'file-write': 'Files and streams · writes',
    'network': 'Network and local sockets', 'process': 'Processes and commands',
    'credentials': 'Credentials', 'plugin': 'Plugins and dynamic code',
    'logging': 'Logs and notifications', 'clipboard': 'Clipboard',
    'config': 'Configuration', 'terminal': 'Terminal I/O',
}
SCOPES = {
    'sshpilot': 'Python in src/sshpilot/ and run.py, including bundled Python. Parsed with the Python syntax tree.',
    'flickterm': 'C source and headers in src/ and plugin-api/. A tokenizer matches direct calls in function bodies.',
}
# A file's primary area is only a navigation hint. Category is determined per call.
AREAS = {
    'sshpilot': [
        ('Plugins', r'/plugins?/|/plugin_'),
        ('Host identity', r'known_hosts|host_key'),
        ('Port forwarding', r'forward|tunnel'),
        ('File transfers', r'sftp|scp_|transfer|file_manager|privileged_file'),
        ('Keys', r'authorized_keys|/keys/|key_'),
        ('Login and secrets', r'credential|secret|askpass|passphrase|login_profile|interaction|keyring|password|bitwarden'),
        ('Backups and imports', r'backup|import_export|_import'),
        ('SSH and sessions', r'/ssh/|/ssh_launch|session|pty_|control_master|launcher|process_|command_exec'),
        ('Configuration', r'config|settings|preferences|connection'),
        ('Terminal and clipboard', r'terminal|paste|clipboard|broadcast'),
        ('Logging and diagnostics', r'diagnostic|/log|debug'),
        ('API and automation', r'/api/|/mcp/|/cli/|agent_client'),
        ('Platform integration', r'/platform/|flatpak|appimage'),
        ('Background service', r'/daemon/'),
    ],
    'flickterm': [
        ('Plugins',r'plugin'), ('Diagnostic reports',r'diagnostic'),
        ('Instance communication',r'instance'), ('Host commands',r'flick-host|process|program'),
        ('Authentication',r'askpass'), ('Shell integration',r'shell-integration'),
        ('Terminal panes',r'pane|flick-tab|path|split'), ('Desktop integration',r'window|application|hotkey|autostart|dropdown'),
        ('Preferences',r'preference|profile|font|theme|appearance|shortcut')
    ]
}



# Review prompts explain what a reader can inspect. They make no assertions
# about the result and never count as call-level documentation.
GUIDE = {
    'Plugins': 'Which code does the app load, who selects it and what can it access once loaded?',
    'Host identity': 'Where is a server key read or changed? Which decisions does the app leave to OpenSSH?',
    'Port forwarding': 'Which address accepts connections and which machine connects to the destination?',
    'File transfers': 'Which paths are local and which are remote? Check overwrites, permissions and helper processes.',
    'Keys': 'Which steps read a public key, open a private key or change the list of authorized keys?',
    'Login and secrets': 'Follow a password or passphrase from the prompt to storage, retrieval and deletion. Check what gets logged.',
    'Backups and imports': 'Which fields leave the app in a backup? What can an imported file replace?',
    'SSH and sessions': 'Which executable, arguments and environment reach the child process? Trace the selected host and SSH options.',
    'Configuration': 'Which settings come from the user, SSH files or defaults? Check which file each save can replace.',
    'Terminal and clipboard': 'Which data moves between a terminal and the clipboard? Check what needs user confirmation.',
    'Logging and diagnostics': 'Which details reach logs and reports, and which are removed before sharing?',
    'API and automation': 'Which clients can request an action? Follow their inputs to the operation the service performs.',
    'Platform integration': 'Which files, environment values and host services can the app use on this platform?',
    'Background service': 'Which requests reach the service and what state or child processes remain when a window closes?',
    'Diagnostic reports': 'Which events reach a report? Check redaction before text reaches a file or the clipboard.',
    'Instance communication': 'Which process receives the request? Check how its sender, arguments and working directory are handled.',
    'Host commands': 'Which commands reach the host? Follow the working directory, arguments, environment and terminal descriptors.',
    'Authentication': 'How is a prompt associated with its requester, and where does the response go?',
    'Shell integration': 'Which shell events reveal a command or working directory? Check who can read or receive them.',
    'Terminal panes': 'How are shells started? Follow text between a process, terminal pane, log and clipboard.',
    'Desktop integration': 'Which text crosses into desktop notifications, the clipboard or another app? Check the conditions for each action.',
    'Preferences': 'Which settings persist across launches, and how do they affect later terminal or plugin behavior?',
    'Other files': 'These paths have no specific component label. Inspect the enclosing function and the callers that supply its inputs.',
}


def component_map(files, release):
    """Group all files once. Retain areas with zero matches or skipped files."""
    groups = {}
    for f in files:
        name = f['area']
        group = groups.setdefault(name, dict(question=GUIDE[name], files=0, skipped=0, total=0, review=0))
        group['skipped' if f.get('skip') else 'files'] += 1
        calls = f['calls']
        group['total'] += len(calls)
        group['review'] += sum(c['review'] for c in calls)
        if release:
            for k, count in [('documented', sum(bool(c['note']) for c in calls)),
                             ('undocumented', sum(not c['note'] for c in calls)),
                             ('related_test', sum(c['related_test'] for c in calls))]:
                group[k] = group.get(k, 0) + count
    return groups


def area(project, path):
    return next((label for label, regex in AREAS[project] if re.search(regex, path)), 'Other files')


def scan_revision(directory, commit, key, cache=None):
    cache = {} if cache is None else cache
    scanner = py_inventory if key == 'sshpilot' else c_inventory
    files = []
    for path, blob, source, skip in source_files(directory, commit, key):
        marker = (key, path, blob)
        if not skip and marker in cache:
            files.append(cache[marker])
            continue
        row = dict(path=path, blob=blob, calls=[])
        if not skip and b'\r' in source.replace(b'\r\n',b''):
            skip = 'Unsupported carriage-return line endings'
        if not skip:
            try:
                row['calls'] = scanner.scan(path, source.decode('utf-8-sig'))
            except UnicodeDecodeError:
                skip = 'Cannot decode as UTF-8'
            except (SyntaxError, RecursionError, ValueError) as exc:
                skip = 'Parser could not read this file (' + type(exc).__name__ + ')'
        if skip:
            row['skip'] = skip
        else:
            generated.annotate(key,source,row['calls'])
            cache[marker] = row
        files.append(row)
    require(files and any('skip' not in f for f in files), f'No readable sources for {key}')
    return dict(commit=commit, files=files)


def collect(data, snapshot, *, fetch=False, local=None):
    raw = {}
    with repositories(data, snapshot, fetch=fetch, local=local) as clones:
        for key, meta in data['projects'].items():
            cache = {}
            raw[key] = {}
            for label, revision in [('release', meta['commit']), ('branch', snapshot[key]['main_sha'])]:
                result = scan_revision(clones[key], revision, key, cache)
                raw[key][label] = result
                skipped = sum('skip' in f for f in result['files'])
                print(f"{key} {label} {revision} · {len(result['files'])} files · {skipped} skipped", flush=True)
    return raw


def _bind(key, plan, data):
    """Only explicit call-level annotations can receive documentation credit."""
    refs = {q['id']: q for q in data['entries'] if q['project'] == key}
    notes, bindings = {}, {}
    for ident, note in plan['notes'].items():
        require(note['path'] and all(x not in ('', '.', '..') for x in note['path'].split('/'))
                and re.fullmatch(OID, note['blob']) and isinstance(note['line'], int) and note['line'] > 0
                and isinstance(note['column'], int) and note['column'] > 0 and note['symbol'].strip(),
                f'Invalid source anchor for {ident}')
        stamp = tuple(note[k] for k in ('path','blob','line','column','symbol'))
        require(stamp not in bindings and note['description'].strip() and note['label'].strip(),
                f'Duplicate or empty annotation {ident}')
        bindings[stamp] = ident
        obj = dict(note)
        if note.get('question'):
            rec = refs.get(note['question'])
            require(rec is not None and any(s['path']==note['path'] and s['blob']==note['blob']
                    and s['lines'][0]<=note['line']<=s['lines'][1] and s['kind']=='code'
                    for s in rec['sources']), f'Annotation {ident} falls outside its cited code')
            if note.get('test_scope'):
                require(any(s['kind']=='test' for s in rec['sources']), 'Missing related test')
        else:
            require(not note.get('test_scope'), 'Missing test record')
        notes[ident] = obj
    for flow in plan['flows']:
        require(flow['name'].strip() and flow['limit'].strip(), 'Missing diagram description')
        require(len(flow['steps']) >= 2 and set(flow['steps']) <= set(notes), 'Bad diagram references')
    return notes, bindings


def _view(key, src, other, bindings, notes, release, repo):
    files, seen, matched = [], set(), set()
    other_files = {f['path']: f for f in other['files']}
    counts = dict(files=0, skipped=0, total=0, documented=0, related_test=0, undocumented=0, review=0)
    require(src['files'], 'Empty source inventory')
    for f in src['files']:
        path, blob = f['path'], f['blob']
        require(path and path not in seen and re.fullmatch(OID,blob) and
                not any(s in ('','..','.') for s in path.split('/')), 'Invalid inventory path or blob')
        seen.add(path)
        other_row = other_files.get(path)
        diff = ('missing' if release else 'added') if other_row is None else (
            'changed' if blob!=other_row['blob'] else 'same')
        if other_row and other_row.get('skip'):
            diff = 'unreadable'
        obj = dict(path=path, blob=blob, area=area(key,path), change=diff, calls=[],
                   url=f'https://github.com/{repo}/blob/{src["commit"]}/{quote(path)}')
        if f.get('skip'):
            require(not f['calls'], 'Skipped file contains calls')
            obj['skip'] = f['skip']
            counts['skipped'] += 1
        else:
            counts['files'] += 1
        positions = set()
        for call in f['calls']:
            pos = (call['line'], call['column'], call['symbol'])
            require(call['category'] in CATEGORIES and call['rule'] in RULES and
                    0 < call['line'] <= call['end'] and call['column'] > 0 and pos not in positions,
                    f'Unexpected call site in {path}')
            positions.add(pos)
            ident = bindings.get((path,blob,*pos)) if release else None
            if ident:
                matched.add(ident)
            review = diff!='same' or call['rule'] in ('py.open.dynamic','c.open.read','c.open.dynamic')
            related = bool(ident and notes[ident].get('test_scope'))
            obj['calls'].append(dict(call, note=ident, review=review, related_test=related))
            counts['total'] += 1
            counts['review'] += int(review)
            if release:
                counts['documented' if ident else 'undocumented'] += 1
                counts['related_test'] += int(related)
        files.append(obj)
    if not release:
        for k in ('documented','undocumented','related_test'):
            counts.pop(k)
    groups = component_map(files, release)
    require(all(sum(g[k] for g in groups.values()) == count for k,count in counts.items()),
            'Component totals disagree with inventory')
    return dict(commit=src['commit'], files=files, counts=counts, components=groups), matched


def summarize(data, snapshot, inputs, plans):
    require(inputs.keys()==data['projects'].keys(), 'Expected inventory for all apps')
    projects = {}
    for key,p in data['projects'].items():
        scans = inputs[key]
        obs = snapshot[key]
        require(scans['release']['commit']==p['commit'] and scans['branch']['commit']==obs['main_sha'],
                'Stale inventory revision')
        plan = plans[key]
        require(plan['commit']==p['commit'], f'Update architecture references for {key} before publication')
        notes, bindings = _bind(key, plan, data)
        release, matched = _view(key,scans['release'],scans['branch'],bindings,notes,True,p['repo'])
        branch, _ = _view(key,scans['branch'],scans['release'],{}, {},False,p['repo'])
        missing = sorted(set(notes)-matched)
        require(not missing, f'{key} annotations no longer match the release: {missing}')
        projects[key] = dict(name=p['name'], repo=p['repo'], tag=p['tag'], observed=obs['checked_at'],
                             scope=SCOPES[key], default_branch=obs.get('default_branch','main'),
                             notes=notes, flows=plan['flows'], release=release, branch=branch)
    return dict(schema='software-evidence/inventory/1', projects=projects, categories=CATEGORIES,
                rules=RULES, scanner=sha(b''.join((HERE/f).read_bytes() for f in
                ['py_inventory.py','c_inventory.py','inventory_git.py','architecture.py','py_facts.py','c_facts.py','generated.py','curated_git.py','curated_c.py','curated_py.py','curated_py_facts.py','curated_c_facts.py'])))


def extract(report):
    """Recover scanner input for independently rebuilding counts, links and diagrams."""
    data = {}
    for key,project in report['projects'].items():
        data[key] = {}
        for view in ('release','branch'):
            rows = []
            for f in project[view]['files']:
                base = {k:f[k] for k in ('path','blob','skip') if k in f}
                base['calls'] = [{k:a[k] for k in ('line','column','end','category','symbol','function','rule','fact','span') if k in a}
                                 for a in f['calls']]
                rows.append(base)
            data[key][view] = dict(commit=project[view]['commit'],files=rows)
    return data


def add_explorer(files, data, snapshot, inputs, execution=None, pilot=None):
    report = summarize(data, snapshot, inputs, read(DATA/'architecture.json'))
    report['history'] = 'history/catalog.json' in files
    extra = {}
    if pilot is not None:
        from .investigation_page import add
        extra['investigations'] = add(files,report,pilot,execution['origin'])
    evidence = generated.add(files,report,execution)
    payload = encode(report)
    files['architecture/inventory.json'] = payload
    template = (HERE/'explorer.html').read_text(encoding='utf-8')
    script = (HERE/'explorer.js').read_text(encoding='utf-8')
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    # Data lives in an inert JSON node, never executable markup.
    html = template.replace('@@CSS@@',(HERE/'explorer.css').read_text(encoding='utf-8'))
    html = html.replace('@@DIGEST@@',digest).replace('@@SCRIPT@@',script)
    from . import shell
    html = shell.wrap(html, '../', 'evidence')
    files['architecture/index.html'] = html.replace('@@DATA@@',payload.decode().replace('<','\\u003c')).encode()
    return {**extra,'generated':evidence,'page':'architecture/index.html','inventory':'architecture/inventory.json','sha256':sha(payload)}
