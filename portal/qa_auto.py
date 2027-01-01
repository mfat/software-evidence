"""One command that reviews a repository and writes a small site, for a hosted build.

A project owner who does not program adds one workflow file to their repository. That
workflow runs ``portal qa auto``. It reads the newest commit, runs the chosen static
scanners and AI scanners, and writes a review page with its data files.

AI scanners come from three places, all optional:

- the tool asks a hosted model itself (program "api", see qa_api),
- the tool starts an installed agent program (claude, codex, custom),
- the owner's own agent wrote a reply earlier and committed it under ``.github/software-evidence/``.

A committed reply is data from the repository under review. It is used only when it
belongs to exactly the code being reviewed, and it passes the same quote check as any
other reply. A configured AI scanner that produced nothing stays visible as "not used".
"""
from pathlib import Path
import re
import tempfile

from . import core, inventory_git, qa_check, qa_config, qa_protocol as protocol, qa_reported, qa_run
from .core import require

# Under .github, so a review treats saved replies as project housekeeping and not as the project's own code.
FOLDER = '.github/software-evidence'
SAVED = 'software-evidence/saved-reply/1'
STATUS = 'software-evidence/auto/1'
NONE = dict(name='none', version='static scanners only', kind='none')
NOTHING = 'No AI scanner ran for this review, so nothing was written about this question.'


def _head(git):
    commit = inventory_git._git(git, 'rev-parse', '--verify', 'HEAD^{commit}').decode('ascii').strip()
    return inventory_git._oid(commit)


def _top(git, commit):
    """Every file of a commit with its content ID, without the folder that holds saved replies."""
    raw = inventory_git._git(git, 'ls-tree', '-r', '-z', '--full-tree', commit)
    return sorted(row for row in raw.split(b'\0')
                  if row and not row.split(b'\t', 1)[1].startswith(FOLDER.encode() + b'/'))


def _blob(git, commit, path, limit=protocol.MAX_INPUT):
    """A small file from a commit, or None when it is absent or too large."""
    try:
        size = int(inventory_git._git(git, 'cat-file', '-s', f'{commit}:{path}').strip())
        if size > limit:
            return None
        return inventory_git._git(git, 'cat-file', 'blob', f'{commit}:{path}')
    except ValueError:
        return None


def saved_path(name):
    return f'{FOLDER}/reply-{name}.json'


def blank(req):
    """The reply of a review with static scanners only. It states nothing."""
    return dict(request_sha256=req['request_sha256'], agent=dict(NONE),
                answers=[dict(id=q['id'], status='unsure', claims=[], limits=NOTHING, searches=[])
                         for q in req['questions']])


# ---- the owner's own agent -----------------------------------------------------------------

def start(repo, git, out):
    """Pin the newest commit and write the request an agent answers. Nothing is written into the project."""
    git = Path(git).resolve()
    commit = _head(git)
    dirty = inventory_git._git(git, 'status', '--porcelain', '--untracked-files=no').decode('utf-8', 'replace')
    changed = [row[3:] for row in dirty.splitlines() if not row[3:].strip('"').startswith(FOLDER + '/')]
    require(not changed, 'Commit your changes first. The review describes one exact commit. Changed: '
            + ', '.join(changed[:5]))
    req = protocol.request(repo, None, commit)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'request.json').write_bytes(core.encode(req))
    return req, out / 'request.json'


def save(repo, git, reply_path, name, request_path):
    """Check an agent's reply and store it in the project, ready to commit."""
    require(qa_config.NAME.fullmatch(name), 'Names are short and lower case')
    git = Path(git).resolve()
    req = protocol.load(request_path)
    require(isinstance(req.get('repo'), str) and req['repo'].casefold() == repo.casefold(), 'The request is for another repository')
    repo = req['repo']
    reply = protocol.load(reply_path)
    report = qa_check.check(req, reply, git)
    require(same_code(git, req['commit'], _head(git)), 'The code changed since the request was made. Start again.')
    folder = git / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    target = git / saved_path(name)
    target.write_bytes(core.encode(dict(schema=SAVED, repo=repo, commit=req['commit'], reply=reply)))
    return report, target


def same_code(git, old, new):
    """True when two commits hold the same files apart from the saved replies."""
    try:
        inventory_git._commit(git, old)
        return _top(git, old) == _top(git, new)
    except ValueError:
        return False


def _saved(git, head, repo, reader):
    """(pinned commit, reply) for one committed reply, or (None, reason it cannot be used)."""
    raw = _blob(git, head, saved_path(reader.name))
    if raw is None:
        return None, ('No reply has been saved for this AI scanner yet. Run your agent with the line from the '
                      'setup page, then commit the file it writes.')
    try:
        data = core.decode(raw)
        require(type(data) is dict and set(data) == {'schema', 'repo', 'commit', 'reply'} and data['schema'] == SAVED
                and isinstance(data['repo'], str) and data['repo'].casefold() == repo.casefold()
                and isinstance(data['commit'], str)
                and re.fullmatch(core.OID, data['commit'])
                and type(data['reply']) is dict and type(data['reply'].get('agent')) is dict, 'bad file')
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, 'The saved reply is not in the expected form. Run your agent again.'
    if not same_code(git, data['commit'], head):
        return None, (f'The saved reply describes an older version of the code ({data["commit"][:12]}). '
                      'Run your agent again to review the current version.')
    reply = data['reply']
    # The model name is the agent's own word. The name and kind come from the settings, so a saved
    # reply is always labelled as an AI scanner.
    stated = reply['agent'].get('version')
    version = stated if isinstance(stated, str) and 0 < len(stated) <= 100 and stated.isprintable() and stated.strip() else 'unstated'
    reply = dict(reply, agent=dict(name=reader.name, version=version, kind='model',
                                   settings=(qa_run.settings(reader) + ' · reply saved in the repository · model name self-reported')[:300]))
    return (data['commit'], data['repo']), reply


def reported_path(name):
    return f'{FOLDER}/reported-{name}.json'


def _reported(git, head, req, reader):
    """Call sites the owner's agent reported and committed: (file, None), (None, why it is unusable) or (None, None)."""
    raw = _blob(git, head, reported_path(reader.name))
    if raw is None:
        return None, None
    try:
        data = core.decode(raw)
        stated = qa_reported.validate(data).get('version')
        require(data['repo'].casefold() == req['repo'].casefold(), 'another repository')
    except (ValueError, UnicodeDecodeError, RecursionError, KeyError, TypeError):
        return None, 'The saved file of reported call sites is not in the expected form. Report them again.'
    if not same_code(git, data['commit'], req['commit']):
        return None, (f'The reported call sites describe an older version of the code ({data["commit"][:12]}). '
                      'Report them again for the current version.')
    # The name and kind come from the settings, so a committed file is always labelled as an AI scanner.
    reporter = dict(name=reader.name, kind='model')
    if stated:
        reporter['version'] = stated
    return dict(data, repo=req['repo'], commit=req['commit'], reporter=reporter), None


# ---- the hosted run --------------------------------------------------------------------------

def auto(repo, git, config, out, commit=None, summary=None):
    """Review the newest commit with everything that is configured and write the site folder."""
    from . import qa_page, qa_second
    from .qa_brief import brief
    git = Path(git).resolve()
    head = inventory_git._oid(commit) if commit else _head(git)
    inventory_git._commit(git, head)
    chosen = config.scanners(git)
    models = [r for r in config.readers if r.kind == 'model']
    not_used, pinned, saved = [], None, []
    for reader in models:
        if reader.run == 'manual':
            where, reply = _saved(git, head, repo, reader)
            if where is None:
                not_used.append(dict(name=reader.name, reason=reply))
            elif pinned not in (None, where):
                not_used.append(dict(name=reader.name, reason='It was saved for another commit than the first saved '
                                     'reply. Run this agent again.'))
            else:
                pinned = where
                saved.append((reader, reply))
    # A saved reply names the commit it read and spells the repository name as its request did.
    # The code there is the same as at the newest commit.
    req = protocol.request(pinned[1], None, pinned[0]) if pinned else protocol.request(repo, None, head)
    replies = []
    for reader, reply in saved:
        try:
            protocol.validate(req, reply)
            replies.append((reader.name, reply))
        except (ValueError, KeyError, TypeError) as error:
            not_used.append(dict(name=reader.name, reason=f'The saved reply was rejected: {str(error)[:160]}'))
    with tempfile.TemporaryDirectory() as tmp:
        for reader in models:
            if reader.run != 'launch':
                continue
            try:
                home = qa_run.prepare(req, reader, tmp)
                replies.append((reader.name, protocol.load(qa_run.launch(req, reader, home, git))))
            except (ValueError, OSError) as error:
                not_used.append(dict(name=reader.name, reason=f'It was started and gave no usable reply: {str(error)[:200]}'))
    if not replies:
        replies = [(None, blank(req))]
    context = {}
    reported, reported_not_used = [], []
    for reader in models:
        if reader.run == 'manual':
            data, reason = _reported(git, head, req, reader)
            if data is not None:
                reported.append(data)
            elif reason:
                reported_not_used.append(dict(name=reader.name, reason=reason))
    report = qa_check.check(req, replies[0][1], git, page_context=context, chosen=chosen, reported=reported)
    if reported_not_used:
        report['reported_not_used'] = reported_not_used
    for _, reply in replies[1:]:
        qa_second.attach(report, qa_check.check(req, reply, git, chosen=chosen))
    if not_used:
        report['not_used'] = not_used
    out = Path(out)
    out.mkdir(parents=True, mode=0o755)
    files = {'report.json': core.encode(report), 'brief.json': core.encode(brief(report)),
             'request.json': core.encode(req), 'index.html': qa_page.render(report, context).encode(),
             '.nojekyll': b''}
    for n, (name, reply) in enumerate(replies):
        # The original replies, so anyone can repeat the check and see what was left out.
        files['response.json' if n == 0 else f'response-{name}.json'] = core.encode(reply)
    for data in reported:
        files[f'reported-{data["reporter"]["name"]}.json'] = core.encode(data)
    status = dict(schema=STATUS, repo=repo, commit=req['commit'], newest_commit=head,
                  ai_scanners=[name for name, _ in replies if name], not_used=not_used,
                  static_scanners=[dict(name=r['name'], enabled=r['enabled'], files=r['files'], call_sites=r['call_sites'])
                                   for r in report['scanners']],
                  counts=report['counts'], tool=report['tool'])
    if reported or reported_not_used:
        shown, new, left = qa_reported.totals(report.get('reported'))
        status['reported_call_sites'] = dict(shown=shown, not_found_by_a_static_scanner=new, left_out=left,
                                             not_used=reported_not_used)
    files['status.json'] = core.encode(status)
    for name, raw in files.items():
        with (out / name).open('xb') as handle:
            handle.write(raw)
    text = describe(status)
    if summary:
        with open(summary, 'a', encoding='utf-8') as handle:
            handle.write(text + '\n')
    return status, text


def describe(status):
    """A short plain-language account of the run, in Markdown."""
    on = [s for s in status['static_scanners'] if s['enabled']]
    off = [s['name'] for s in status['static_scanners'] if not s['enabled']]
    rows = ['## Software Evidence review', '',
            f'Reviewed `{status["repo"]}` at commit `{status["commit"][:12]}`.', '',
            '- Static scanners on: ' + (', '.join(f'{s["name"]} ({s["files"]} files, {s["call_sites"]} call sites)' for s in on) or 'none'),
            '- Static scanners off: ' + (', '.join(off) or 'none'),
            '- AI scanners used: ' + (', '.join(status['ai_scanners']) or 'none'),
            f'- Statements shown: {status["counts"]["claims"]} · left out because a quote was not found: '
            f'{status["counts"]["rejected_claims"]}']
    rows += [f'- **Not used: {row["name"]}.** {row["reason"]}' for row in status['not_used']]
    if 'reported_call_sites' in status:
        r = status['reported_call_sites']
        rows.append(f'- Call sites reported by an AI scanner: {r["shown"]} shown, {r["not_found_by_a_static_scanner"]} of them '
                    f'not found by a static scanner · left out because the line does not read as quoted: {r["left_out"]}')
        rows += [f'- **Reported call sites not used: {row["name"]}.** {row["reason"]}' for row in r['not_used']]
    return '\n'.join(rows)


# ---- command line ----------------------------------------------------------------------------

def add_parsers(commands):
    run = commands.add_parser('auto', help='Review the newest commit and write a small site, for a hosted build')
    run.add_argument('repo', metavar='OWNER/REPO')
    run.add_argument('--git', type=Path, required=True, help='A clone of the project with its history')
    run.add_argument('--commit', help='Full commit ID, default the checked-out commit')
    run.add_argument('--config', type=Path, help='Settings file, default evidence.toml when present')
    run.add_argument('--out', type=Path, default=Path('review-site'))
    run.add_argument('--summary', type=Path, help='A file to append a short account of the run to')
    first = commands.add_parser('agent-start', help='Write the request for your own AI agent to answer')
    first.add_argument('repo', metavar='OWNER/REPO')
    first.add_argument('--git', type=Path, default=Path('.'))
    first.add_argument('--out', type=Path, help='Folder for request.json, default inside .git so it is never committed')
    last = commands.add_parser('agent-save', help="Check your agent's reply and store it in the project")
    last.add_argument('repo', metavar='OWNER/REPO')
    last.add_argument('reply', type=Path)
    last.add_argument('--git', type=Path, default=Path('.'))
    last.add_argument('--name', default='my-agent')
    last.add_argument('--request', type=Path, help='The request from agent-start, default its usual place')


def _work(args):
    return args.git.resolve() / '.git' / 'software-evidence'


def main(args):
    if args.operation == 'auto':
        config = qa_config.load(args.config)
        status, text = auto(args.repo, args.git, config, args.out, args.commit, args.summary)
        print(text)
        print(args.out / 'index.html')
        return 0
    if args.operation == 'agent-start':
        req, path = start(args.repo, args.git, args.out or _work(args))
        print(f'Request written to {path}')
        print(f'It covers commit {req["commit"]} and has {len(req["questions"])} questions.')
        print('Answer it as its "instructions" field says, save the reply as a JSON file outside the project '
              'folder, then run: python3 -m portal qa agent-save ' + args.repo + ' REPLY.json')
        return 0
    report, target = save(args.repo, args.git, args.reply, args.name, args.request or _work(args) / 'request.json')
    counts = report['counts']
    print(f'Saved {target}')
    print(f'{counts["claims"]} statements kept · {counts["rejected_claims"]} left out because a quote was not found')
    for a in report['answers']:
        if a['rejected_claims']:
            print(f'  {a["id"]}: {a["rejected_claims"]} statement(s) with a quote that is not in the code. Fix and save again.')
    print('Now commit this file and push. The review page updates by itself.')
    return 2 if counts['rejected_claims'] else 0
