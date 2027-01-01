"""Compile immutable question records and a separate, dated status snapshot."""
import hashlib
import json
from datetime import date, datetime
from pathlib import Path
import re
import tempfile
from .trust import make_declaration, check_declaration

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / 'data'
PROJECT = r'[a-z][a-z0-9-]{0,62}'
OID = r'[a-f0-9]{40}'
DIGEST = r'[a-f0-9]{64}'
TAG = r'[a-zA-Z0-9][a-zA-Z0-9._+-]{0,127}'
FORMAT = 'software-evidence/1'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       separators=(',', ':')) + '\n').encode('utf-8')


def require(value, message):
    if not value:
        raise ValueError(message)


def _unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, 'Duplicate key in JSON object')
        result[k] = v
    return result


def decode(raw):
    return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
                      parse_constant=lambda c: require(False, f'Bad number {c}'))


def read(path):
    return decode(Path(path).read_bytes())


def load(folder=DATA):
    return read(folder/'records.json'), read(folder/'snapshot.json')


def _match(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value)


def _text(row, fields):
    for key in fields.split():
        require(isinstance(row.get(key), str) and row[key].strip() and '\0' not in row[key],
                f'Missing or empty {key}')


def _positive(n):
    return type(n) is int and n > 0


def validate(data, snapshot):
    require(data.get('schema') == 1, 'Unexpected authoring schema')
    projects = data['projects']
    require(projects and projects.keys() == snapshot.keys(), 'Project snapshot mismatch')
    for key, p in projects.items():
        require(_match(PROJECT, key), 'Invalid project ID')
        _text(p, 'name release_date')
        date.fromisoformat(p['release_date'])
        require(_match(r'[a-zA-Z0-9_-]+/(?!\.{1,2}$)[a-zA-Z0-9._-]+', p['repo'])
                and _match(TAG, p['tag']) and _match(OID, p['commit']), 'Invalid project pin')
        s = snapshot[key]
        datetime.fromisoformat(s['checked_at'])
        require(_match(OID, s['main_sha']) and _match(OID, s['latest_sha'])
                and _match(TAG, s['latest_tag']), 'Invalid observed version')
        require(p['tag'] != s['latest_tag'] or p['commit'] == s['latest_sha'], 'Tag conflict')
        require(all(v in ('open', 'closed') for v in s['issues'].values()), 'Invalid issue status')
        require(s['advisories'] is None or (isinstance(s['advisories'], list) and all(
            _match(r'GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}', a) for a in s['advisories'])),
            'Invalid advisory observation')
    ids = set()
    seen = set()
    for row in data['entries']:
        key = row['project']
        require(key in projects and _match(PROJECT, row['id']) and row['id'] not in ids,
                'Unknown project or invalid/duplicate question ID')
        seen.add(key)
        ids.add(row['id'])
        _text(row, 'topic title short question summary limits check')
        require(isinstance(row['sources'], list) and row['sources'], 'Missing evidence')
        for src in row['sources']:
            _text(src, 'path explain excerpt')
            if 'step' in src:
                _text(src['step'], 'title icon detail')
            first, last = src['lines']
            require(_positive(first) and _positive(last) and first <= last
                    and last-first < 500 and len(src['excerpt'].split('\n')) == last-first+1,
                    'Bad line range or excerpt length')
            path = src['path']
            require(path.isprintable() and ':' not in path and '\\' not in path and all(
                part not in ('', '.', '..') for part in path.split('/')), 'Unsafe source path')
            require(src['kind'] in ('code', 'test', 'guide', 'settings'), 'Bad evidence type')
            require(_match(OID, src['blob']) and snapshot[key]['release_files'].get(path) == src['blob'],
                    f'Missing or conflicting release blob for {path}')
        if row['run'] is not None:
            run = row['run']
            _text(run, 'platform result')
            require(run['commit'] == projects[key]['commit'] and
                    all(_positive(run[f]) for f in ('job', 'workflow')), 'Wrong job pin')
        for event in row['history']:
            _text(event, 'label detail')
            kind, value = event['kind'], event['id']
            require((kind == 'issue' and _positive(value)) or
                    (kind == 'commit' and _match(OID, value)) or
                    (kind == 'release' and _match(TAG, value)), 'Invalid history reference')
            if 'compare' in event:
                require(_match(OID, event['compare']), 'Invalid comparison point')
    require(seen == projects.keys(), 'No questions for a project')


def _check_profiles(profiles, projects):
    require(isinstance(profiles, dict) and profiles.keys() == projects.keys()
            and all(isinstance(p, dict) for p in profiles.values()), 'Supply one profile per app')


def _archive_publisher(projects, profiles):
    """A new publisher cannot inherit declarations from the reference site's history."""
    base = 'https://mfat.github.io/software-evidence'
    if (set(projects) != {'sshpilot', 'flickterm'}
            or any(p['repo'] != 'mfat/' + key for key, p in projects.items())
            or any(p['base_url'].rstrip('/') != base or p['produced_by']['humans'][0]['name'] != 'mfat'
                   for p in profiles.values())):
        return False
    # A trailing slash is immaterial and is removed when serializing the URL.
    approved = read(DATA / 'publishers.json')
    return (isinstance(approved, dict) and approved.keys() == projects.keys()
            and all(approved[k] in (dict(p, base_url=base), dict(p, base_url=base + '/'))
                    for k, p in profiles.items()))


def compile_files(data, snapshot, profiles=None, no_trust=False, scans=None, execution=None, pilot=None, agent_inputs=None, auto_history=None, generated_tests=None, desktop_tests=None, repositories=None, behavior_tests=None, verification_trials=None, with_releases=False, recovery_data=None, onboarding_site=None, with_guide=False, reviews_site=None):
    from .render import page
    validate(data, snapshot)
    projects = data['projects']
    if profiles is not None:
        require(not no_trust, 'Cannot combine publisher profiles with no_trust')
        _check_profiles(profiles, projects)
    files = {'.nojekyll': b'', 'snapshot.json': encode(snapshot)}
    cards, indexes, declarations = [], {}, {}
    mode = 'off' if profiles is None else 'publisher'
    for key, p in projects.items():
        index = dict(p, project=key, claims=[])
        for row in data['entries']:
            if row['project'] != key:
                continue
            record = dict(row, release=p, schema=FORMAT,
                          run_evidence='historical_job_summary' if row['run'] else 'test_source_only')
            raw = encode(record)
            digest = sha(raw)
            files[f'{key}/records/{digest}.json'] = raw
            index['claims'].append(dict(question_id=row['id'], question=row['question'], digest=digest))
            cards.append((record, digest, raw))
        encoded = encode(index)
        h = sha(encoded)
        indexes[key] = h
        files[f'{key}/evidence.json'] = files[f'{key}/indexes/{h}.json'] = encoded
        if profiles is not None:
            declaration = make_declaration(key, index, h, profiles[key])
            check_declaration(declaration)
            files[f'{key}/trust.md'] = declarations[key] = declaration
        license_path = BASE/'licenses'/f'{key}.txt'
        if license_path.is_file():
            files[f'licenses/{key}.txt'] = license_path.read_bytes()
    catalog = dict(schema=FORMAT, indexes=indexes, trust=mode, order=list(projects),
                   snapshot='snapshot.json')
    if mode == 'publisher':
        catalog['declarations'] = {key: f'{key}/trust.md' for key in projects}
    if profiles is not None and _archive_publisher(projects, profiles):
        from .archive import add_archive
        add_archive(files, DATA/'archive')
        catalog['history'] = 'history/catalog.json'
    require(execution is None or scans is not None,'Test results require the pinned source inventory')
    require(pilot is None or execution is not None, 'Investigations require a matching execution')
    if scans is not None:
        from .architecture import add_explorer
        catalog['architecture'] = add_explorer(files, data, snapshot, scans, execution, pilot)
    if generated_tests is not None:
        from . import matrix, investigation_page
        require(pilot is not None,'Generated tests require the release inventory')
        catalog['generated_tests'] = matrix.publish(files,generated_tests,execution['origin'])
        files['investigations/index.html'] = investigation_page.render(
            decode(files['investigations/report.json']),show_generated=True)
    if desktop_tests is not None:
        from . import desktop
        require(generated_tests is not None,'Desktop tests require the full release inventory')
        catalog['desktop_tests'] = desktop.publish(files,desktop_tests,execution['origin'],projects)
    if agent_inputs is not None:
        from . import agent_site
        require(pilot is not None,'Agent requests require the release investigation inventory')
        catalog['agents'] = agent_site.add(files,data,snapshot,agent_inputs,daily=auto_history is not None)
    if auto_history is not None:
        from . import automatic_site
        require(agent_inputs is not None, 'Missing pinned release requests')
        catalog['automatic_evidence'] = automatic_site.add(files,data,auto_history)
    require(not behavior_tests or repositories, 'Behavior results require source reports')
    if verification_trials is not None:
        from . import trials
        require(repositories,'Verification trials require the repository section')
        where=next(iter(repositories.values()))['origin']
        catalog['verification_trials']=trials.publish(files,verification_trials,where)
    if repositories is not None:
        from . import project_site
        catalog['repositories'] = project_site.publish(files,repositories,projects,behavior_tests,
                                                        show_trials=verification_trials is not None)
    if onboarding_site is not None:
        from . import onboarding
        catalog[onboarding.NAME] = onboarding.publish(files, onboarding_site)
    if reviews_site is not None:
        from . import qa_site
        catalog[qa_site.NAME] = qa_site.publish(files, reviews_site)
    if recovery_data is not None:
        from . import recovery_site
        catalog['recovery'] = recovery_site.publish(files, recovery_data, repositories, behavior_tests)
    if with_releases:
        from . import release_history
        catalog['release_history'] = release_history.publish(files, DATA / 'releases')
    if with_guide:
        import handbook
        files.update(handbook.render())
        catalog['guide'] = 'guide/index.html'
    files['catalog.json'] = encode(catalog)
    from . import assistants, home, setup_page, shell
    present = dict(answers=bool(cards), explorer=scans is not None, pilot=pilot is not None,
                   agents=agent_inputs is not None, automatic=auto_history is not None,
                   generated=generated_tests is not None, desktop=desktop_tests is not None,
                   repositories=bool(repositories), trials=verification_trials is not None,
                   releases=with_releases, history='history' in catalog, guide=with_guide,
                   recovery=recovery_data is not None, onboarding=onboarding_site is not None,
                   reviews=reviews_site is not None,
                   setup=reviews_site is not None,
                   comparison='comparison' in catalog.get('release_history', {}))
    # The public address comes from the publisher profiles, never from the generator.
    address = None
    if profiles:
        address = next(iter(profiles.values()))['base_url'].rstrip('/') + '/'
    files['index.html'] = home.render(present, reviews_site, address)
    files[shell.ICON_LICENCE] = (BASE / shell.ICON_LICENCE).read_bytes()
    files[assistants.PAGE] = assistants.render(present, reviews_site, address)
    files[assistants.GUIDE] = assistants.guide(present, reviews_site, address)
    if present['setup']:
        # Built with the review section only. The fixed release build reads no Git state and stays unchanged.
        files[setup_page.PAGE] = setup_page.render(address)
    files['answers.html'] = shell.wrap(
        page(cards, snapshot, declarations, mode, explorer=present['explorer'], pilot=present['pilot'],
             agents=present['agents'], automatic=present['automatic'], generated=present['generated'],
             desktop=present['desktop'], repositories=repositories, show_trials=present['trials'],
             show_releases=with_releases, show_history=present['history'], show_guide=with_guide,
             show_recovery=present['recovery'], show_onboarding=present['onboarding'],
             show_reviews=present['reviews'], show_comparison=present['comparison']), '', 'evidence')
    for row, digest, raw in cards:
        key = row['project']
        files[f'{key}/claims/{digest}/index.html'] = shell.wrap(
            page([(row, digest, raw)], snapshot, declarations, mode, single=True), '../../../', 'evidence')
    files['SHA256SUMS'] = inventory(files)
    return files


def inventory(files):
    return ''.join(f'{sha(raw)}  {name}\n' for name, raw in sorted(files.items())
                   if name != 'SHA256SUMS').encode()


def _read_tree(root, schema=FORMAT):
    require(not root.is_symlink() and root.is_dir(), 'Expected an ordinary site directory')
    files = {}
    for f in root.rglob('*'):
        require(not f.is_symlink() and (f.is_dir() or f.is_file()), 'Unsafe generated tree')
        if f.is_file():
            files[f.relative_to(root).as_posix()] = f.read_bytes()
    require('catalog.json' in files and 'SHA256SUMS' in files and
            files['SHA256SUMS'] == inventory(files), 'Unexpected files or failed site checksums')
    require(decode(files['catalog.json'])['schema'] == schema, 'Unknown site format')
    return files


def build(root, data, snapshot, profiles=None, no_trust=False, scans=None, execution=None, pilot=None, agent_inputs=None, auto_history=None, generated_tests=None, desktop_tests=None, repositories=None, behavior_tests=None, verification_trials=None, with_releases=False, recovery_data=None, onboarding_site=None, with_guide=False, reviews_site=None):
    """Only replace a previous generated site with an intact manifest."""
    files = compile_files(data, snapshot, profiles, no_trust, scans, execution, pilot, agent_inputs, auto_history, generated_tests, desktop_tests, repositories, behavior_tests, verification_trials, with_releases, recovery_data, onboarding_site, with_guide, reviews_site)
    return write_tree(root,files,FORMAT)


def write_tree(root,files,schema):
    """Safely replace an intact site of the same format."""
    root = Path(root).absolute()
    require(not root.is_symlink() and root.name not in ('', '.', '..'), 'Unsafe output path')
    root.parent.mkdir(parents=True, exist_ok=True)
    if root.exists():
        require(root.is_dir(), 'Output must be a directory')
        if any(root.iterdir()):
            old = _read_tree(root,schema)
            allowed_dirs = {str(p) for name in old for p in Path(name).parents}
            require(all(str(f.relative_to(root)) in allowed_dirs for f in root.rglob('*') if f.is_dir()),
                    'Unexpected directory in site')
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage, backup = Path(tmp)/'new', Path(tmp)/'old'
        for name, raw in files.items():
            target = stage/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        _read_tree(stage,schema)
        if root.exists():
            root.rename(backup)
        try:
            stage.rename(root)
        except BaseException:
            if backup.exists():
                backup.rename(root)
            raise
    return sha(files['SHA256SUMS'])


def unpack_site(root, expected=None):
    files = _read_tree(root)
    pin = sha(files['SHA256SUMS'])
    if expected is not None:
        require(pin == expected, 'Independent SHA256SUMS pin mismatch')
    catalog = decode(files['catalog.json'])
    snapshot = decode(files['snapshot.json'])
    require(catalog['trust'] in ('off', 'publisher'), 'Unknown declaration mode')
    require(len(set(catalog['order'])) == len(catalog['order']) and
            set(catalog['order']) == catalog['indexes'].keys(), 'Bad catalog order')
    projects, rows = {}, []
    for key in catalog['order']:
        h = catalog['indexes'][key]
        require(_match(PROJECT, key) and _match(DIGEST, h), 'Invalid catalog reference')
        raw = files[f'{key}/evidence.json']
        require(sha(raw) == h and files[f'{key}/indexes/{h}.json'] == raw, 'Index hash mismatch')
        index = decode(raw)
        require(index.pop('project') == key, 'Incorrect project')
        claims = index.pop('claims')
        projects[key] = index
        for ref in claims:
            digest = ref['digest']
            require(_match(DIGEST, digest), 'Invalid claim digest')
            raw = files[f'{key}/records/{digest}.json']
            require(sha(raw) == digest, 'Claim hash mismatch')
            row = decode(raw)
            require(row['project'] == key and row['release'] == index and row['id'] == ref['question_id']
                    and row['question'] == ref['question'], 'Claim index mismatch')
            rows.append(row)
    data = dict(schema=1, projects=projects, entries=rows)
    validate(data, snapshot)
    return files, catalog, data, snapshot, pin


def verify(root, expected=None, *, trust=False, profiles=None, project=None, git=None):
    from .git_objects import verify_git
    files, catalog, data, snapshot, pin = unpack_site(root, expected)
    mode = catalog['trust']
    if trust or profiles is not None:
        require(mode == 'publisher', 'This build omits declarations')
    if profiles is not None:
        _check_profiles(profiles, data['projects'])
    trusted = profiles is not None
    if mode == 'publisher':
        # Without an independent profile, only check self-consistency. With a
        # trusted profile the complete byte-for-byte rebuild below uses it.
        if not trusted:
            profiles = {}
        for key in data['projects']:
            require(f'{key}/trust.md' in files, 'Missing publisher declaration')
            if not trusted:
                raw = files[f'{key}/trust.md']
                check_declaration(raw)
                import yaml
                decl = yaml.safe_load(raw.decode().split('\n---\n')[0])
                profile = {k: decl[k] for k in ('license','last_reviewed','produced_by','governance')}
                profile['base_url'] = decl['canonical'].removesuffix(f'/{key}/trust.md')
                profiles[key] = profile
    scans = None
    if 'architecture' in catalog:
        from .architecture import extract
        scans = extract(decode(files['architecture/inventory.json']))
    execution = decode(files['architecture/probes.json']) if 'architecture/probes.json' in files else None
    pilot = (decode(files['investigations/report.json'])['execution']
             if 'investigations/report.json' in files else None)
    agent_inputs = None
    if 'agents' in catalog:
        from . import agent_site
        agent_inputs = agent_site.restore(files)
    auto_history = None
    if 'automatic_evidence' in catalog:
        from . import automatic_site
        auto_history = automatic_site.restore(files)
    generated_tests = None
    if 'generated_tests' in catalog:
        from .matrix import PATH
        generated_tests = decode(files[PATH])['execution']
    desktop_tests = None
    if 'desktop_tests' in catalog:
        from . import desktop
        desktop_tests = decode(files[desktop.PATH])['execution']
    repositories = behavior_tests = None
    if 'repositories' in catalog:
        from . import project_site
        repositories=project_site.restore(files,project_site.PREFIX)
        behavior_tests=project_site.restore_tests(files,project_site.PREFIX)
    verification_trials=None
    if 'verification_trials' in catalog:
        from . import trials
        verification_trials=decode(files[trials.PATH])
    recovery_data = None
    if 'recovery' in catalog:
        require(repositories and behavior_tests, 'Missing repository reports for recovery')
        recovery_data = (project_site.restore(files, 'recovery/source/'), decode(files['recovery/report.json']))
    onboarding_site = None
    if 'onboarding' in catalog:
        from .onboarding import PREFIX
        onboarding_site = {k[len(PREFIX):]: v for k, v in files.items() if k.startswith(PREFIX)}
    reviews_site = None
    if 'reviews' in catalog:
        from .qa_site import PREFIX as REVIEWS
        reviews_site = {k[len(REVIEWS):]: v for k, v in files.items() if k.startswith(REVIEWS)}
    regenerated = compile_files(data, snapshot, profiles, no_trust=mode == 'off', scans=scans,
                                execution=execution, pilot=pilot, agent_inputs=agent_inputs, auto_history=auto_history,
                                generated_tests=generated_tests,desktop_tests=desktop_tests,repositories=repositories,
                                behavior_tests=behavior_tests,verification_trials=verification_trials,
                                with_releases='release_history' in catalog, recovery_data=recovery_data,
                                onboarding_site=onboarding_site, with_guide='guide' in catalog,
                                reviews_site=reviews_site)
    require(files == regenerated, 'Output does not reproduce from the indexed records with this generator')
    rows = data['entries']
    report = dict(questions=len(rows), spans=sum(len(r['sources']) for r in rows),
                  summary_count=sum(r['run'] is not None for r in rows), manifest_sha256=pin,
                  pin='match' if expected else 'not_provided', site='match', declarations=mode,
                  reference_validator='pass' if mode == 'publisher' else 'not_run',
                  publisher_profile='match' if trusted else 'not_supplied',
                  git='not_run', application_tests='not_run')
    if verification_trials is not None:
        report['verification_trials']=len(verification_trials['trials'])
    if behavior_tests:
        report['recorded_behavior']={k:r['counts'] for k,r in behavior_tests.items()}
    if repositories is not None:
        report['repositories']={key:row['release']['counts'] for key,row in repositories.items()}
    if scans is not None:
        overview = decode(files['architecture/inventory.json'])
        report['inventory'] = {key:{label:item[label]['counts'] for label in ('release','branch')}
                               for key,item in overview['projects'].items()}
        report['automatic'] = {}
        for key,item in overview['projects'].items():
            counts = {}
            for rev in ('release','branch'):
                raw = item[rev]['automatic']
                counts[rev] = {metric:sum(group[metric] for group in raw.values())
                               for metric in ('total','checked','pending','without_note')}
            report['automatic'][key] = counts
        if execution is not None:
            report['recorded_cases'] = {key:entry['results'] for key,entry in execution['projects'].items()}
        if generated_tests is not None:
            report['recorded_combinations'] = sum(map(len,generated_tests['results'].values()))
        if desktop_tests is not None:
            report['recorded_desktop_steps'] = {
                k:desktop.outcomes(k,result) for k,result in desktop_tests['results'].items()}
        if pilot is not None:
            report['recorded_investigations'] = pilot['results']
    if git is not None and project not in data['projects'] and repositories and project in repositories:
        from . import projects
        checks=projects.verify(repositories[project],project,git)
        return dict(report,project=project,git=checks['git'],checks=[checks])
    if git is not None:
        require(project in data['projects'], 'Specify one catalog project for Git verification')
        sources = [src for r in rows if r['project'] == project for src in r['sources']]
        checks = verify_git(dict(data['projects'][project], sources=sources), git)
        if scans is not None and all(c['state']=='match' for c in checks):
            from .architecture import scan_revision
            frozen = scans[project]['release']
            match = scan_revision(git, frozen['commit'], project) == frozen
            if match and agent_inputs is not None:
                agent_site.verify_git(files, project, git)
            checks.append(dict(check='inventory', state='match' if match else 'mismatch',
                               detail='Re-scanned the release from local Git objects.'))
        report.update(project=project, checks=checks)
        states = {c['state'] for c in checks}
        report['git'] = 'mismatch' if 'mismatch' in states else 'incomplete' if 'incomplete' in states else 'match'
    return report
