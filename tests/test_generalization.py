"""Portable analysis may not know about the reference applications."""

import ast
import re
from pathlib import Path
from unittest import TestCase

from portal import frameworks, language_adapters, projects, review_scan, review_wrappers
from tests import test_project_cli


class Independence(TestCase):
    def test_core_boundary(self):
        portal = Path(review_scan.__file__).parent
        names = {
            'sshpilot',
            'flickterm',
            'tvhplayer',
            'flick_',
            'mfatfm_',
            'mfat/',
            'askpass_utils',
            'secret_storage.password_spec',
        }
        names.update(
            p['repo'].lower()
            for directory in (
                'data/projects',
                'data/evaluation/projects',
                'data/phase12/projects',
                'data/phase13/projects',
                'data/phase14/projects',
                'data/phase15/projects',
                'data/phase16/projects',
            )
            for p in projects.registry(portal.parent / directory).values()
        )
        files = set(portal.glob('qa*.py')) | set(portal.glob('review*.*')) | set(portal.glob('project*.py'))
        files.add(portal / 'compiler' / 'analyze.cjs')
        files.update(
            portal / f'{n}.py'
            for n in (
                'c_inventory',
                'c_facts',
                'py_inventory',
                'py_facts',
                'frameworks',
                'language_adapters',
                'inventory_git',
            )
        )
        for path in sorted(files):
            src = path.read_text()
            with self.subTest(path=path.name):
                self.assertFalse([x for x in names if x in src.lower()])
                self.assertNotRegex(src, r'\bcurated_\w+')
                if path.suffix == '.py':
                    for node in ast.walk(ast.parse(src)):
                        if isinstance(node, ast.Constant) and isinstance(node.value, str):
                            self.assertIsNone(re.fullmatch(r'[0-9a-f]{40}', node.value))

    def test_language_scope(self):
        self.assertIsNone(language_adapters.adapter('wrong.py.txt'))
        self.assertEqual(language_adapters.adapter('code.h').name, 'c')
        self.assertEqual(language_adapters.adapter('code.py').name, 'python')
        self.assertEqual(
            len(projects.EXTENSIONS),
            sum(len(a.extensions) for a in language_adapters.LANGUAGES.values()),
        )

    def test_framework_lookalikes(self):
        for text in [
            '@db.get("/")\ndef read(): pass',
            'from fastapi import FastAPI\napi=FastAPI()\napi=other\n@api.get("/")\ndef read(): pass',
            'import click as c\nc=other\n@c.command()\ndef read(): pass',
        ]:
            self.assertFalse(review_scan._parse('example.py', text.encode()).roots)
        self.assertEqual(
            frameworks.summary([], [{'packages': [['flask'], 0], 'path': 'requirements.txt'}]),
            {'Flask': {'source': [], 'declarations': ['requirements.txt']}},
        )

    def test_wrappers_reject_ambiguity_and_cycles(self):
        def fn(to):
            return {'path': 'unit.py', 'calls': [[1, 'work', to]]}

        effects = [['id', 'unit.py', 1, 'os.remove', 'delete', 1, 0, None]]
        self.assertFalse(review_wrappers.discover([fn(1), fn(0)], effects))
        self.assertFalse(review_wrappers.discover([fn(1), fn(None)], effects + effects))
        rows = [fn(1), fn(None)]
        rows[0]['calls'] *= 2
        self.assertEqual(review_wrappers.discover(rows, effects), [[1, 0, [1]]])


class FreshRepo(TestCase):
    setUp = test_project_cli.Portable.setUp
    cli = test_project_cli.Portable.cli
    git = test_project_cli.Portable.git

    def test_automatic_adapter_and_wrapper(self):
        (self.clone / 'entry.py').write_text("""from flask import Flask as Factory
from util import save
app=Factory(__name__)
@app.put('/PRIVATE-VALUE')
def update(): save()
raise RuntimeError('never import')
""")
        (self.clone / 'util.py').write_text('import os\ndef save(): os.remove("private")\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'new framework')
        self.git('tag', 'v3')
        args = list(self.add)
        args[args.index('v2')] = 'v3'
        self.cli(*args, '--out', self.site)
        self.cli(
            'check',
            '--registry',
            self.registry,
            '--site',
            self.site,
            '--replay',
            '--git',
            'example-client=' + str(self.clone),
        )
        from portal.core import read

        graph = read(self.report)['review']['graph']
        self.assertIn('Flask', graph['frameworks'])
        self.assertEqual(
            sorted(
                len(path) for _, k, path in graph['wrappers'] if graph['effects'][k][3] == 'os.remove'
            ),
            [1, 2],
        )
        self.assertTrue(any(graph['reverse']))
        self.assertNotIn('PRIVATE-VALUE', self.report.read_text())
        self.assertIn('href="#op-', (self.folder / 'review.html').read_text())
