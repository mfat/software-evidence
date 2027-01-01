"""Static scanners find call sites in code. AI scanners and people write statements about it.

Every static scanner is optional. A static scanner is a program with fixed rules and no AI. It reads one source file as text and reports call sites: a line, one of the fixed
categories and a rule name. It never runs or imports the code it reads. Built-in scanners
cover the languages in portal.language_adapters. An operator can register further scanners
by module name. A scanner is never loaded from the repository being scanned.
"""
from dataclasses import dataclass
import importlib
from pathlib import Path
import re
from typing import Callable, Optional

from .architecture import CATEGORIES
from .core import require
from .language_adapters import LANGUAGES

NAME = re.compile(r'[a-z][a-z0-9-]{0,30}')
ABOUT = {
    'python': 'Calls in Python files, read with the standard ast module.',
    'c': 'Named C API calls in function bodies.',
    'javascript': 'Node core API calls in JavaScript files.',
    'typescript': 'Node core API calls in TypeScript files.',
}


@dataclass(frozen=True)
class Scanner:
    """``scan(path, text)`` returns rows of ``{"line", "category", "rule"}``. Built-ins leave it unset."""
    name: str
    extensions: tuple
    about: str
    scan: Optional[Callable] = None
    builtin: bool = False


def builtin():
    return {name: Scanner(name, tuple(lang.extensions), ABOUT.get(name, 'Built-in language scanner.'), builtin=True)
            for name, lang in LANGUAGES.items()}


def _inside(path, root):
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def load(modules, target=None):
    """Import registered scanner modules. Refuse one that lives in the scanned repository."""
    found = {}
    for name in modules:
        require(isinstance(name, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]*', name), 'Invalid scanner module name')
        module = importlib.import_module(name)
        origin = getattr(module, '__file__', None)
        require(origin is not None and (target is None or not _inside(origin, target)),
                'A scanner cannot be loaded from the repository it scans')
        scanner = getattr(module, 'SCANNER', None)
        require(isinstance(scanner, Scanner) and not scanner.builtin and callable(scanner.scan),
                f'{name} must define SCANNER = portal.scanners.Scanner(...) with a scan function')
        require(NAME.fullmatch(scanner.name or '') and scanner.name not in LANGUAGES and scanner.name not in found,
                'Scanner names are short, lower case and unique')
        require(isinstance(scanner.extensions, tuple) and scanner.extensions
                and all(isinstance(x, str) and re.fullmatch(r'\.[A-Za-z0-9_+-]{1,12}', x) for x in scanner.extensions),
                'A scanner lists the file endings it reads, such as (".go",)')
        require(isinstance(scanner.about, str) and 0 < len(scanner.about) <= 200, 'Describe the scanner in one line')
        found[scanner.name] = scanner
    return found


@dataclass(frozen=True)
class Selection:
    """Which scanners run. ``available`` also holds the ones that were switched off."""
    available: dict
    enabled: frozenset

    def on(self, name):
        return name in self.enabled

    def extra(self, path):
        suffix = Path(path).suffix
        return [s for s in self.available.values()
                if not s.builtin and s.name in self.enabled and suffix in s.extensions]


def choose(use=None, extra=(), target=None):
    """``use`` None runs every known scanner. A list runs exactly those. An empty list runs none."""
    available = {**builtin(), **load(extra, target)}
    if use is None:
        return Selection(available, frozenset(available))
    require(isinstance(use, (list, tuple)) and all(isinstance(n, str) for n in use), 'List static scanner names')
    unknown = sorted(set(use) - available.keys())
    require(not unknown, 'Unknown static scanner: ' + ', '.join(unknown) + '. Known: ' + ', '.join(sorted(available)))
    return Selection(available, frozenset(use))


ALL = choose()


def rows(scanner, path, text):
    """Run one registered scanner on one file and accept only well-formed call sites."""
    found = scanner.scan(path, text)
    require(isinstance(found, list) and len(found) <= 20000, 'A scanner returns a list of call sites')
    lines = text.count('\n') + 1
    result = []
    for row in found:
        require(isinstance(row, dict) and set(row) == {'line', 'category', 'rule'}, 'A call site has line, category and rule')
        require(type(row['line']) is int and 1 <= row['line'] <= lines, 'A call site names a line of the file')
        require(row['category'] in CATEGORIES, 'Unknown category. Use one of: ' + ', '.join(CATEGORIES))
        require(isinstance(row['rule'], str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}', row['rule']),
                'A rule name is short, without spaces')
        # The rule always says which scanner produced it.
        rule = row['rule'] if row['rule'].startswith(scanner.name + '.') else f'{scanner.name}.{row["rule"]}'
        result.append(dict(line=row['line'], category=row['category'], rule=rule))
    return result
