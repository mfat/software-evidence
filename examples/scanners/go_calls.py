"""Example add-on scanner for Go. A starting point, not a complete Go analysis.

It looks for a short list of standard-library calls by name on each line, after removing
comments and string literals. It does not resolve imports, aliases or methods on values.
Register it with ``extra = ["examples.scanners.go_calls"]`` in evidence.toml.
"""
import re

from portal.scanners import Scanner

CALLS = {
    'network': ('http.Get', 'http.Post', 'http.NewRequest', 'http.ListenAndServe', 'net.Dial', 'net.Listen'),
    'process': ('exec.Command', 'exec.CommandContext', 'os.StartProcess', 'syscall.Exec'),
    'file-write': ('os.WriteFile', 'os.Create', 'os.Remove', 'os.RemoveAll', 'os.Rename', 'os.MkdirAll'),
    'file-read': ('os.ReadFile', 'os.Open', 'os.ReadDir'),
}
PATTERNS = [(category, name, re.compile(r'(?<![\w.])' + re.escape(name) + r'\s*\('))
            for category, names in CALLS.items() for name in names]
TEXT = re.compile(r'"(?:\\.|[^"\\])*"|`[^`]*`|\'(?:\\.|[^\'\\])*\'')


def scan(path, text):
    rows, block = [], False
    for number, line in enumerate(text.split('\n'), 1):
        if block:
            if '*/' not in line:
                continue
            line, block = line.split('*/', 1)[1], False
        line = TEXT.sub('""', line)
        line = re.sub(r'/\*.*?\*/', '', line)
        if '/*' in line:
            line, block = line.split('/*', 1)[0], True
        line = line.split('//', 1)[0]
        for category, name, pattern in PATTERNS:
            if pattern.search(line):
                rows.append(dict(line=number, category=category, rule=name))
    return rows


SCANNER = Scanner(name='go-calls', extensions=('.go',), scan=scan,
                  about='Example: a few Go standard-library calls, matched by name.')
