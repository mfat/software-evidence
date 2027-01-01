"""The operator's choice of static scanners, AI scanners and people, from one TOML file. Nothing here comes from a target."""
from dataclasses import dataclass
from pathlib import Path
import re
import tomllib

from . import runtime as live, scanners
from .core import require

NAME = re.compile(r'[a-z][a-z0-9-]{0,30}')
PROGRAMS = ('claude', 'codex', 'custom', 'api')
PROVIDERS = ('github', 'openai', 'anthropic', 'openrouter')
FILE = 'evidence.toml'


@dataclass(frozen=True)
class Reader:
    """Someone who writes statements: an AI scanner (kind model) or a person (kind human)."""
    name: str
    kind: str = 'model'          # model or human
    run: str = 'manual'          # manual: you run it. launch: the tool starts the program
    program: str | None = None   # claude, codex or custom
    model: str | None = None
    effort: str | None = None
    max_turns: int | None = None
    args: tuple = ()             # further arguments, passed as written
    command: tuple = ()          # for program "custom": the whole command, with {prompt} and {model}
    timeout: int = 1800
    note: str | None = None      # free text shown with the reader's label
    provider: str | None = None  # for program "api": github, openai, anthropic or openrouter
    base_url: str | None = None  # for program "api": another service that speaks the OpenAI chat format
    key_env: str | None = None   # for program "api": the environment variable that holds the key


@dataclass(frozen=True)
class Config:
    use: tuple | None = None     # None: every known scanner
    extra: tuple = ()
    readers: tuple = ()          # AI scanners and people, in file order
    runtime: live.Settings = live.Settings()   # runtime scanners, used only by `qa runtime`

    def scanners(self, target=None):
        return scanners.choose(None if self.use is None else list(self.use), self.extra, target)


def _text(value, size, what):
    require(isinstance(value, str) and 0 < len(value) <= size and value.isprintable(), f'Invalid {what}')
    return value


def _words(value, what):
    require(isinstance(value, list) and len(value) <= 40 and all(isinstance(x, str) and x.isprintable() and len(x) <= 2000
                                                                 for x in value), f'{what} is a list of texts')
    return tuple(value)


def _member(row, kind, seen):
    allowed = set(Reader.__dataclass_fields__) - {'kind'}
    require(isinstance(row, dict) and 'name' in row and set(row) <= allowed, 'Unknown setting for ' + (
        'an AI scanner' if kind == 'model' else 'a person'))
    name = row['name']
    require(isinstance(name, str) and NAME.fullmatch(name) and name not in seen, 'Names are short, lower case and unique')
    seen.add(name)
    run = row.get('run', 'manual')
    require(run in ('manual', 'launch'), 'run is manual or launch')
    program = row.get('program')
    require(program is None or program in PROGRAMS, 'Known programs: ' + ', '.join(PROGRAMS))
    if kind == 'human':
        require(set(row) <= {'name', 'note'}, 'A person takes a name and a note')
    require(run == 'manual' or program, 'Only an AI scanner with a program can be launched')
    command = _words(row.get('command', []), 'command')
    require((program == 'custom') == bool(command), 'Give "command" exactly when the program is custom')
    require(not command or any('{prompt}' in part for part in command), 'A custom command needs a {prompt} part')
    # Only settings with a checked command-line flag are mapped. Everything else goes in "args".
    require(program == 'claude' or ('effort' not in row and 'max_turns' not in row),
            'effort and max_turns apply to the claude program. Pass other settings in "args"')
    api = {'provider', 'base_url', 'key_env'} & set(row)
    require(program == 'api' or not api, 'provider, base_url and key_env apply to the api program')
    if program == 'api':
        # The tool itself sends the requests, so it needs a model name and exactly one place to send them.
        require('model' in row and not row.get('args') and ('provider' in row) != ('base_url' in row),
                'The api program needs "model" and either "provider" or "base_url", and takes no "args"')
        require(row.get('provider') is None or row['provider'] in PROVIDERS, 'Known providers: ' + ', '.join(PROVIDERS))
        require('base_url' not in row or (isinstance(row['base_url'], str) and len(row['base_url']) <= 300
                                          and re.fullmatch(r'https://[A-Za-z0-9.-]+(:\d{1,5})?(/[A-Za-z0-9._~/-]*)?', row['base_url'])),
                'base_url is an https address without a query')
        require('key_env' not in row or (isinstance(row['key_env'], str) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,60}', row['key_env'])),
                'key_env is the name of an environment variable, in capitals')
        require('base_url' not in row or 'key_env' in row, 'Name the key variable with key_env when you set base_url')
    turns, timeout = row.get('max_turns'), row.get('timeout', 1800)
    require(turns is None or (type(turns) is int and 1 <= turns <= 1000), 'max_turns is a whole number')
    require(type(timeout) is int and 10 <= timeout <= 86400, 'timeout is a number of seconds')
    return Reader(
        name=name, kind=kind, run=run, program=program,
        model=_text(row['model'], 100, 'model') if 'model' in row else None,
        effort=_text(row['effort'], 30, 'effort') if 'effort' in row else None,
        max_turns=turns, args=_words(row.get('args', []), 'args'), command=command, timeout=timeout,
        note=_text(row['note'], 200, 'note') if 'note' in row else None,
        provider=row.get('provider'), base_url=row.get('base_url'), key_env=row.get('key_env'))


def parse(data):
    require(isinstance(data, dict) and set(data) <= {'static_scanners', 'ai_scanners', 'people', 'runtime_scanners'},
            'Unknown section in the settings file. Use static_scanners, ai_scanners, runtime_scanners and people')
    scan = data.get('static_scanners', {})
    require(isinstance(scan, dict) and set(scan) <= {'use', 'extra'}, 'The static_scanners section takes "use" and "extra"')
    use = _words(scan['use'], 'static_scanners.use') if 'use' in scan else None
    extra = _words(scan.get('extra', []), 'static_scanners.extra')
    members, seen = [], set()
    for key, kind in (('ai_scanners', 'model'), ('people', 'human')):
        rows = data.get(key, [])
        require(isinstance(rows, list) and len(rows) <= 12, f'List entries as [[{key}]]')
        members.extend(_member(row, kind, seen) for row in rows)
    return Config(use, extra, tuple(members), live.settings(data.get('runtime_scanners', {})))


def load(path=None):
    """Read the settings file. Without one, every built-in static scanner runs and no AI scanner is configured."""
    if path is None:
        path = Path(FILE)
        if not path.is_file():
            return Config()
    with open(path, 'rb') as handle:
        return parse(tomllib.load(handle))
