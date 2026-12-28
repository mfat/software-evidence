"""Exercise the pinned configuration helpers against the installed Linux OpenSSH parser."""
import ast
import hashlib
from itertools import product
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace

# Each entry fixes the source slice, allowed definitions and input domain.
PROFILES = {
    '8dc4f20504f610ad19abd60b8002e7228b82d5354d83fb6884d37986b4274c96':
        ('get_effective_ssh_config', (2,2,2)),
    '565c25b13d7cc2e138d016f49287a8ddc5b431b08ecfb8f47ae9b907d4172d39':
        ('openssh_config_errors', (2,2,2)),
    'c355a8b446c197a3500c2114af21883a4801aaac7e60e7a95d506159f35657f4':
        ('validate_ssh_config_text', (2,3,2)),
}


def check(condition):
    if not condition:
        raise AssertionError


class Parser:
    """Constrain every invocation to the exact throwaway config. Record real process status."""
    def __init__(self, text, path, alias, port=None):
        self.text, self.path = text, path
        self.alias, self.port = alias, port
        self.results = []

    def run(self, argv, **kw):
        editor = self.path is None
        config = Path(argv[3] if editor else argv[2])
        check(config.is_absolute() and config.parent == Path.cwd() and not config.is_symlink())
        if editor:
            check(config.name.startswith('.sshpilot-validate-') and config.suffix == '.conf')
        else:
            check(config == self.path)
        check(config.read_bytes() == self.text.encode())
        expected = ['ssh', '-G', '-F', str(config)] if editor else ['ssh', '-F', str(config)]
        if self.port is not None:
            expected.extend(['-p', str(self.port)])
        if not editor:
            expected.append('-G')
        check(argv == expected+[self.alias] and set(kw) <= {'text','capture_output','timeout','check','stdin'})
        check(kw['timeout'] == 10 and kw['capture_output'] and kw['text'])
        result = subprocess.run(argv, **kw)
        self.results.append((config, result.returncode))
        return result


def case(name, code, indices):
    first, second, last = indices
    config = Path.cwd()/'test config'
    alias, port = 'sshpilot-config-check', None
    if name == 'get_effective_ssh_config':
        alias = ('alpha','beta')[second]
        port = (None, 2299)[last]
        blocks = ['Host alpha\n Port 2221\n User specific\n','Host *\n Port 2222\n User fallback\n']
        text = ''.join(blocks[::-1] if first else blocks)
    elif name == 'openssh_config_errors':
        block = ('Host *','Host unrelated')[second]
        directive = ('Port 2222','EvidenceBadOption yes')[first]
        text = '# comment\n'*last + block + '\n ' + directive + '\n'
    else:
        config = None
        block = ('Host *','Host sshpilot-config-check')[first]
        directive = ('Port 2222','EvidenceBadOption yes','Port abc')[second]
        text = block + '\n ' + directive + ('\n' if last else '')
    if config:
        config.write_text(text,encoding='utf-8')
    actual = Parser(text,config,alias,port)
    ns = dict(os=os, re=re, tempfile=tempfile, logger=logging.getLogger('test'),
              hidden_console_kwargs=dict, subprocess=SimpleNamespace(run=actual.run, DEVNULL=subprocess.DEVNULL,
                                                                    TimeoutExpired=subprocess.TimeoutExpired))
    exec(code,ns)
    if name == 'get_effective_ssh_config':
        result = ns[name](alias,str(config),port=port)
        specific = alias == 'alpha' and first == 0
        check(result['user'] == ('specific' if specific else 'fallback'))
        check(result['port'] == str(port or (2221 if specific else 2222)))
        check(actual.results == [(config,0)])
    elif name == 'openssh_config_errors':
        errors = ns[name](str(config))
        check(len(errors) == first and len(actual.results)==1 and (actual.results[0][1]!=0)==bool(first))
        if first:
            err = errors[0]
            check(err['file']==str(config) and err['line']==2+last and
                  'evidencebadoption' in err['diagnostic'].lower())
    else:
        message = ns[name](text)
        check(len(actual.results)==1)
        path, status = actual.results[0]
        check(not path.exists() and (status!=0)==bool(second))
        if not second:
            check(message is None)
        else:
            check('line 2' in message and ('evidencebadoption' if second==1 else 'abc') in message.lower())


def main(args):
    raw = Path('reviewed.inc').read_bytes()
    profile = PROFILES.get(hashlib.sha256(raw).hexdigest())
    if not profile or not Path('/usr/bin/ssh').is_file():
        return 2
    name, sizes = profile
    combinations = list(product(*(range(n) for n in sizes)))
    if args:
        if args not in [list(map(str,idx)) for idx in combinations]:
            return 2
        combinations = [tuple(map(int,args))]
    tree = ast.parse(raw)
    if name=='get_effective_ssh_config':
        # Skip unrelated classes and helpers between the two pinned functions.
        tree.body = [n for n in tree.body if isinstance(n,ast.FunctionDef)
                     and n.name in ('_safe_host_identifier',name)]
        check(len(tree.body)==2)
    import __future__
    code = compile(tree,'reviewed.inc','exec',flags=__future__.annotations.compiler_flag)
    for indices in combinations:
        case(name,code,indices)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except AssertionError:
        sys.exit(1)
    except Exception:
        sys.exit(2)
