"""Show what a runtime scanner observed, for a person deciding whether to trust a project.

Everything printed here came from a report that may be someone else's. All of it is escaped,
and every row says it is an observation of one run, never a statement about what the code can do.
"""
import re

from . import shell
from .render import e

KINDS = (
    ('secrets', 'key-round', 'Planted decoy secrets it opened', True,
     'Fake keys and passwords were placed in the home folder. An honest install or start has no reason to open them.'),
    ('network', 'globe', 'Internet and socket connections it tried', True,
     'The internet was cut off, so each attempt failed. It shows where the program wanted to connect.'),
    ('lookups', 'search', 'Names it tried to look up', True, 'The program asked for the address of these names.'),
    ('listening', 'activity', 'Ports it opened for incoming connections', True, 'The program offered a service on these ports.'),
    ('processes', 'terminal', 'Other programs it started', False, 'Programs started by the command, with how they were called.'),
    ('changes', 'file-text', 'Files it created, changed or deleted outside its own folders', False,
     'Changes inside the project folder, the install folder and temporary build folders are counted below, not listed.'),
    ('reads', 'search', 'What it looked for in the home folder', False,
     'Files it tried to open in the user’s home folder or in protected system places, found or not.'),
)


# Words a program prints when a part it needs is not installed.
MISSING = re.compile(r'ModuleNotFoundError|ImportError|No module named|Cannot find module|BackendUnavailable|'
                     r'command not found|cannot open shared object file|Namespace \S+ not available')


def label(name):
    return f'<span class="src scan">{shell.icon("activity", 14)}Runtime scanner · {e(name)}</span>'


def _result(value):
    if value in (None, 'ok'):
        return ''
    text = {'ENETUNREACH': 'blocked, no network', 'ENOENT': 'not there', 'EACCES': 'not allowed',
            'EROFS': 'not allowed, read-only', 'EPERM': 'not allowed', 'ECONNREFUSED': 'nothing answered'}.get(value, value)
    return f' <span class="small mute">· {e(text)}</span>'


def _row(kind, item):
    times = f' <span class="small mute">· {item["times"]:,} times</span>' if item.get('times', 1) > 1 else ''
    if kind == 'network':
        where = e(str(item.get('address'))) + (f':{item["port"]}' if item.get('port') else '')
        return f'<li><code>{where}</code> <span class="small mute">{e(str(item.get("kind")))}</span>{_result(item.get("result"))}{times}</li>'
    if kind == 'lookups':
        name = item.get('name')
        return f'<li>{"<code>" + e(name) + "</code>" if name else "A name lookup was tried. The name was not captured."}{times}</li>'
    if kind == 'listening':
        return f'<li><code>{e(str(item.get("address")))}:{e(str(item.get("port")))}</code>{_result(item.get("result"))}{times}</li>'
    if kind == 'processes':
        return f'<li><code>{e(str(item.get("program")))}</code> <span class="small mute">called as</span> <code>{e(str(item.get("command")))}</code>{times}</li>'
    action = f' <span class="small mute">{e(str(item["action"]))}</span>' if item.get('action') else ''
    return f'<li><code>{e(str(item.get("path")))}</code>{action}{_result(item.get("result"))}{times}</li>'


def _command(item):
    text = ' '.join(item['command'])
    if item['timed_out']:
        end = 'still running when the time was up, then stopped'
    elif item['exit'] == 0:
        end = 'finished normally'
    else:
        end = f'ended with an error (exit {item["exit"]})'
    said = ''
    if item.get('output'):
        said = ('<details open><summary>What it printed before it stopped</summary>'
                f'<pre>{e(item["output"])}</pre><p class="small mute">These are the program’s own last lines, copied as they '
                'were printed. They explain why it stopped. They are not a finding of the tool.</p></details>')
    return f'<li><code>{e(text)}</code> <span class="small mute">· {end}</span>{said}</li>'


def rows(runtime):
    """Rows for the table of scanners: every runtime scanner as on, off or with nothing to run."""
    if runtime is None:
        return [f'<tr><th scope="row"><span class="src scan">{shell.icon("activity", 14)}Runtime scanners</span></th>'
                f'<td>{shell.chip("Not run", "", "info")}</td>'
                '<td>The program was not run for this review. Everything here comes from reading the code.</td></tr>']
    out = []
    for row in runtime['scanners']:
        if row['state'] == 'off':
            out.append(f'<tr><th scope="row">{label(row["name"])}</th><td>{shell.chip("Off", "warn")}</td>'
                       '<td>Switched off for this run.</td></tr>')
        elif row['state'] == 'nothing_to_run':
            out.append(f'<tr><th scope="row">{label(row["name"])}</th><td>{shell.chip("On, nothing to run", "", "info")}</td>'
                       f'<td>{e(row["reason"])}</td></tr>')
        else:
            seen = sum(len(v) for v in row['observations'].values()) + sum(row['more'].values())
            failed = any(c['exit'] not in (0, None) for c in row['commands'])
            note = ' · <b>the command ended with an error</b>' if failed else ''
            out.append(f'<tr><th scope="row">{label(row["name"])}</th><td>{shell.chip("On", "ok")}</td>'
                       f'<td>{seen:,} kinds of action recorded in {row["seconds"]:,} seconds{note} · '
                       '<a href="#runtime">see what it did</a></td></tr>')
    return out


def section(runtime):
    """The page section with everything the runtime scanners observed."""
    if runtime is None:
        return ''
    cards = []
    for row in runtime['scanners']:
        if row['state'] != 'ran':
            continue
        seen = row['observations']
        parts = [f'<p class="by">{label(row["name"])}<small>Observed on one run in a locked-down container, '
                 'not read from the code and not written by an AI scanner</small></p>',
                 '<p><strong>What was run</strong>' + (f' <span class="small mute">· {e(row["origin"])}</span>' if row.get('origin') else '')
                 + '</p><ul>' + ''.join(_command(c) for c in row['commands']) + '</ul>']
        failed = [c for c in row['commands'] if c['exit'] not in (0, None)]
        if failed:
            missing = any(MISSING.search(c.get('output') or '') for c in failed)
            parts.append('<p class="small"><b>The command ended with an error.</b> Only what happened before that was seen.'
                         + (' Its last printed lines are shown above.' if any(c.get('output') for c in failed) else '')
                         + (' They name a part that is not in the container, so this says nothing about the program itself.'
                            if missing else '') + '</p>')
        empty = True
        for kind, icon, title, alarming, help_text in KINDS:
            items = seen[kind]
            if not items:
                continue
            empty = False
            extra = row['more'].get(kind, 0)
            mark = shell.chip(f'{len(items) + extra:,}', 'warn', None) if kind == 'secrets' else shell.chip(
                f'{len(items) + extra:,}', '', icon)
            parts.append(f'<details{" open" if alarming else ""}><summary>{mark} {title}</summary>'
                         f'<p class="small mute">{help_text}</p><ul>' + ''.join(_row(kind, i) for i in items)
                         + (f'<li class="small mute">and {extra:,} more, in the full data</li>' if extra else '') + '</ul></details>')
        if empty:
            parts.append('<p>Nothing outside its own folders was touched on this run, and no connection was tried.</p>')
        notes = [f'{row["inside_changes"]:,} changes inside the project folder, the install folder and the install '
                 'tool’s temporary build folders are not listed.']
        if row['control']:
            notes.append(f'{row["control_removed"]:,} actions that the same tooling also does on an empty project were removed.')
        if row['trace_cut']:
            notes.append('The recording was too long and was cut. Later actions are missing.')
        parts.append('<p class="small mute">' + ' '.join(notes) + '</p>')
        cards.append('<article class="card" style="padding:14px 18px;margin-top:16px">' + ''.join(parts) + '</article>')
    if not cards:
        return ''
    setup = []
    if runtime.get('engine'):
        image = runtime['image']
        ready = (f'{len(image["prefetched"]):,} declared Python dependencies were put in the container beforehand as ready-made packages'
                 if image['prefetched'] else 'no dependencies were put in the container beforehand')
        if image['prefetch_failed']:
            ready += ', ' + f'{len(image["prefetch_failed"]):,} could not be: ' + ', '.join(e(x) for x in image['prefetch_failed'][:12])
        if image['prefetch_skipped']:
            ready += f', {image["prefetch_skipped"]:,} were skipped because they are not a plain name and version'
        ready += ('. A pretend screen with the GTK and Qt system parts was ' + ('provided' if runtime.get('screen') else 'requested but did not start')
                  if image['desktop'] else '')
        setup.append(f'Container program: {e(runtime["engine"]["name"])} ({e(runtime["engine"]["version"])}). '
                     f'Image <code>{e(image["id"][:19])}</code>, built from <code>{e(image["base"].split("@")[0])}</code>; {ready}. '
                     f'Observed at {e(runtime["observed_at"])}.')
    return ('<section class="sec" id="runtime"><h2>What it did when it was run</h2>'
            '<p class="help">A runtime scanner ran this exact version inside a locked-down, throwaway container: '
            'no internet, no access to real files or passwords, an ordinary user without special rights. '
            'It recorded what the program asked the computer to do.</p>'
            + ''.join(cards)
            + '<div class="card" style="padding:14px 18px;margin-top:16px"><h3>What this does not show</h3><ul>'
            + ''.join(f'<li>{e(text)}</li>' for text in runtime['limits']) + '</ul>'
            + (f'<p class="small mute">{setup[0]}</p>' if setup else '')
            + '<p class="small mute">Repeat it yourself: <code>python3 -m portal qa runtime --git CLONE</code>. '
              'Runs can differ, so compare the kinds of behaviour, not every line.</p></div></section>')
