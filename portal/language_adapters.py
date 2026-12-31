"""Trusted built-in language adapters. Never load a plugin from the scanned tree."""

from dataclasses import dataclass
from pathlib import PurePosixPath
from types import ModuleType

from . import c_facts, c_inventory, py_facts, py_inventory, review_ecma


@dataclass(frozen=True)
class Language:
    name: str
    extensions: tuple[str, ...]
    inventory: ModuleType
    checker: ModuleType
    review_parser: str
    portable_modes: bool = False

    def scan(self, source, path='<source>'):
        rows = self.inventory.scan(path, source)
        options = {'portable': True} if self.portable_modes else {}
        return rows, self.checker.facts(source, rows, **options)

    @property
    def facts(self):
        return {**self.checker.FACTS, **getattr(self.checker, 'FOPEN_FACTS', {})}


LANGUAGES = {
    a.name: a
    for a in (
        Language('javascript', ('.js', '.jsx', '.cjs', '.mjs'), review_ecma, review_ecma, 'ecma'),
        Language('typescript', ('.ts', '.tsx', '.cts', '.mts'), review_ecma, review_ecma, 'ecma'),
        Language('python', ('.py',), py_inventory, py_facts, 'ast'),
        Language('c', ('.c', '.h'), c_inventory, c_facts, 'c_tokens', True),
    )
}
BY_EXTENSION = {ext: a for a in LANGUAGES.values() for ext in a.extensions}
EXTENSIONS = tuple(BY_EXTENSION)


def adapter(path):
    return BY_EXTENSION.get(PurePosixPath(path).suffix)
