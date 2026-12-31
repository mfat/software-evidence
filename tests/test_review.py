"""Release review goes through the public CLI without importing any target code."""

import json
from unittest import TestCase

from portal import core
from tests import test_project_cli as fixtures


class Review(TestCase):
    setUp = fixtures.Portable.setUp
    git = fixtures.Portable.git
    cli = fixtures.Portable.cli

    def prepare(self):
        self.marker = self.base / 'executed'
        (self.clone / 'panel.py').write_text(f'''from pathlib import Path
Path({str(self.marker)!r}).touch()
class Panel:
    def wire(self):
        self.upload_button.connect("clicked", self.upload)
        self.menu.triggered.connect(lambda: self.upload())
        self.retry.clicked.connect(getattr(self, "PRIVATE_DYNAMIC"))
    def upload(self):
        self.send()
        self.missing()
    def send(self):
        import subprocess
        subprocess.run("PRIVATE_VALUE", shell=True)
    def second(self):
        a = 123
        b = 456
        print(a, b)
        return a + b
    def third(self):
        a = 123
        b = 456
        print(a, b)
        return a + b
''')
        (self.clone / 'tests').mkdir()
        (self.clone / 'tests/test_panel.py').write_text('''import pytest
def test_upload():
    panel.upload()
@pytest.mark.skip(reason="PRIVATE_REASON")
def test_inactive():
    panel.send()
# panel.missing()
''')
        (self.clone / 'ui.c').write_text('''void act(void) { save(); }
void wire(void) { g_signal_connect(btn, "clicked", G_CALLBACK(act), data); }
void save(void) { puts("PRIVATE_LITERAL"); }
''')
        self.git('add', '.')
        self.git('commit', '-qm', 'release')
        self.git('tag', 'v3')
        self.add[self.add.index('v2')] = 'v3'
        self.cli(*self.add, '--out', self.site)
        self.saved = core.read(self.report)
        self.data = self.saved['review']
        self.pin = self.saved['project']
        self.local = ['--git', 'example-client=' + str(self.clone), '--registry', self.registry]
        self.build = ['build', *self.local, '--out', self.site]
        self.check = ['check', *self.local, '--site', self.site, '--replay']
        self.verify = [
            'verify',
            '--project',
            'example-client',
            '--git',
            self.clone,
            '--report',
            self.report,
        ]

    def test_source_test_calls_and_runtime_are_distinct(self):
        self.prepare()
        funcs = self.data['functions']
        ids = {f['name']: i for i, f in enumerate(funcs)}
        self.assertEqual(
            [event['target'] for event in self.data['events']],
            [ids['Panel.upload'], ids['Panel.upload'], None, ids['act']],
        )
        self.assertEqual(
            funcs[ids['Panel.upload']]['calls'],
            [[9, 'self.send', ids['Panel.send']], [10, 'self.missing', None]],
        )
        self.assertEqual(funcs[ids['act']]['calls'], [[1, 'save', ids['save']]])
        self.assertEqual(self.data['references']['upload'], [[0, 3, 'test_upload', False]])
        self.assertTrue(self.data['references']['send'][0][3])
        self.assertEqual(len(self.data['duplicates']), 1)
        self.assertEqual(self.data['findings'][0]['rule'], 'shell-on')
        self.assertFalse(self.marker.exists())
        self.assertIn('review.html', (self.folder / 'index.html').read_text())
        page = (self.folder / 'review.html').read_text()
        self.assertIn('No workflow run', page)
        for path in self.folder.glob('*'):
            self.assertNotIn(b'PRIVATE_', path.read_bytes())
        (self.clone / 'panel.py').write_text('edited')
        self.cli(*self.check)
        self.assertFalse(self.marker.exists())
        self.data['functions'][ids['Panel.upload']]['calls'].pop()
        self.report.write_bytes(core.encode(self.saved))
        self.cli(*self.verify, fail=True)

    def test_goals_and_rules_require_the_pinned_source(self):
        self.prepare()
        spec = {
            'repo': self.pin['repo'],
            'commit': self.pin['commit'],
            'goal': 'Review <sample> uploads',
            'features': [
                {
                    'title': 'Upload',
                    'criteria': ['Show an error when offline.'],
                    'steps': [['panel.py', 'Panel.upload', 9, 'Request a send.']],
                }
            ],
            'decisions': [
                {
                    'title': 'Keep process launch in the backend',
                    'scope': 'panel.py',
                    'mode': 'forbid',
                    'symbol': 'subprocess.run',
                }
            ],
        }
        profiles = self.base / 'policy'
        profiles.mkdir()
        self.build += ['--reviews', profiles]
        self.check += ['--reviews', profiles]
        target = profiles / 'example-client.json'
        target.write_bytes(core.encode(spec))
        self.cli(*self.build)
        self.cli(*self.check)
        page = (self.folder / 'review.html').read_text()
        self.assertIn('Review &lt;sample&gt; uploads', page)
        self.assertIn('Conflict', page)
        self.assertIn('Show an error when offline.', page)
        self.assertIn('/panel.py#L9', page)
        target.write_bytes(core.encode(dict(spec, goal='changed')))
        self.cli(*self.check, fail=True)
        target.write_bytes(core.encode(dict(spec, commit='0' * 40)))
        self.cli(*self.build, fail=True)
        spec['features'][0]['steps'][0][2] = 1
        target.write_bytes(core.encode(spec))
        self.cli(*self.build, fail=True)

    def test_imported_evidence_requires_matching_files_and_revision(self):
        self.prepare()
        directory = self.base / 'inputs'
        directory.mkdir()
        coverage = {
            'meta': {'version': '7.6.0'},
            'files': {
                'panel.py': {
                    'executed_lines': [8, 9],
                    'missing_lines': [10],
                    'contexts': {'9': ['PRIVATE_CONTEXT']},
                }
            },
        }
        sarif = {
            'version': '2.1.0',
            'runs': [
                {
                    'tool': {'driver': {'name': 'CodeQL'}},
                    'results': [
                        {
                            'ruleId': 'py/example',
                            'level': 'warning',
                            'message': {'text': 'PRIVATE_MESSAGE'},
                            'locations': [
                                {
                                    'physicalLocation': {
                                        'artifactLocation': {'uri': 'panel.py'},
                                        'region': {'startLine': 13},
                                    }
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        binding = {'repo': self.pin['repo'], 'commit': self.pin['commit']}
        for name, data in [('coverage', coverage), ('sarif', sarif)]:
            raw = core.encode(data)
            (directory / f'example-client.{name}.json').write_bytes(raw)
            binding[name] = core.sha(raw)
        manifest = directory / 'example-client.json'
        manifest.write_bytes(core.encode(binding))
        self.cli(*self.build, '--artifacts', directory)
        self.cli(*self.check, '--artifacts', directory)
        self.cli(*self.check, fail=True)
        result = json.loads(self.cli(*self.verify))
        self.assertEqual(result['artifacts'], 'not_replayed')
        page = (self.folder / 'review.html').read_text()
        self.assertIn('py/example', page)
        self.assertNotIn('PRIVATE_', page)
        self.assertNotIn('PRIVATE_', self.report.read_text())
        manifest.write_bytes(core.encode(dict(binding, commit='a' * 40)))
        self.cli(*self.build, '--artifacts', directory, fail=True)
        manifest.write_bytes(core.encode(binding))
        (directory / 'example-client.coverage.json').write_bytes(b'{}')
        self.cli(*self.check, '--artifacts', directory, fail=True)

    def test_removed_test_is_still_cited_at_the_release(self):
        self.prepare()
        self.git('rm', '-q', 'tests/test_panel.py')
        (self.clone / 'tests').mkdir(exist_ok=True)
        (self.clone / 'tests/test_new.py').write_text('def test_new(): pass\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'replace test')
        self.cli(*self.build)
        data = core.read(self.report)['review']
        self.assertEqual(
            data['test_changes'],
            {'removed': ['tests/test_panel.py'], 'added': ['tests/test_new.py'], 'modified': []},
        )
        self.assertIn('upload', data['references'])
        self.cli(*self.check)

    def test_ambiguous_shadowed_and_computed_callbacks_stop(self):
        from portal import review_scan

        unit = review_scan._parse(
            'ui.py',
            b'''def send(): pass
def wire(send):
    button.clicked.connect(send)
class Panel:
    def go(self): pass
    def go(self): pass
    def wire(self):
        button.clicked.connect(self.go)
        self.go()
        button.clicked.connect(options[0])
        button.clicked.connect(other.go)
''',
        )
        functions, events = [], []
        review_scan._link(functions, events, 0, unit)
        self.assertEqual([e['target'] for e in events], [None] * 4)
        self.assertIsNone(functions[-1]['calls'][1][2])

    def test_contexts_do_not_combine_different_tests_or_private_names(self):
        from portal import review_artifacts

        steps = [{'steps': [['m.py', 'f', 7, 'first'], ['m.py', 'g', 8, 'second']]}]
        context = {'7': ['suite::a|run'], '8': ['suite::b|run', 'suite::a|setup']}
        data = {
            'meta': {'version': '7', 'show_contexts': True},
            'files': {'m.py': {'executed_lines': [7, 8], 'missing_lines': [], 'contexts': context}},
        }

        def summarize():
            return review_artifacts._coverage(data, {'m.py'}, steps)

        self.assertEqual(summarize()['shared'], [0])
        context['8'].append('suite::a|run')
        self.assertEqual(summarize()['shared'], [1])
        self.assertNotIn(b'suite::', core.encode(summarize()))
        data['meta']['show_contexts'] = False
        self.assertEqual(summarize()['shared'], [None])
        data['files']['m.py']['missing_lines'] = [8]
        with self.assertRaises(ValueError):
            summarize()

    def test_untrusted_owner_text_never_becomes_markup(self):
        self.prepare()
        from portal import review_page

        self.data['profile'] = {
            'repo': self.pin['repo'],
            'commit': self.pin['commit'],
            'goal': '</script><script>alert(1)</script>',
            'features': [],
            'decisions': [],
        }
        page = review_page.render(self.saved)
        self.assertNotIn(b'<script>alert(1)', page)
        self.assertIn(b'&lt;/script&gt;', page)
        self.assertIn(b'\\u003c/script', page)
        self.assertIn(b"default-src 'none'", page)

    def test_missing_scope_cannot_satisfy_a_design_rule(self):
        self.prepare()
        from portal import review

        policy = {
            'decisions': [
                {'scope': 'absent', 'mode': 'forbid', 'symbol': 'os.system'},
                {'scope': 'panel.py', 'mode': 'require', 'symbol': 'os.system'},
            ]
        }
        rows = review._derive(self.saved, self.data, policy)['decisions']
        self.assertEqual([r['status'] for r in rows], ['Incomplete', 'Required call missing'])

    def test_isolated_cases_need_an_exact_definition_and_show_failures(self):
        self.prepare()
        from portal import review_page

        group = {
            'path': 'panel.py',
            'function': 'Panel.upload',
            'line': 8,
            'end': 10,
            'contract': 'sample',
            'cases': [{'outcome': 'fail'}, {'outcome': 'error'}],
        }
        result = {'results': [group]}
        self.assertIn(b'0 passed', review_page.render(self.saved, result))
        self.assertIn(b'1 failed', review_page.render(self.saved, result))
        group['line'] = 1
        self.assertNotIn(b'1 failed', review_page.render(self.saved, result))

    def test_changed_literal_is_not_an_identical_body(self):
        self.prepare()
        (self.clone / 'panel.py').write_text(
            (self.clone / 'panel.py').read_text().replace('a = 123', 'a = 125', 1)
        )
        self.git('commit', '-qam', 'vary body')
        self.git('tag', 'v4')
        from portal import projects

        project = projects.register('Unrelated/Example_Client', tag='v4', local=self.clone)
        report = projects.collect(
            project, projects.observe(project, self.clone), self.clone, review_profile={}
        )
        self.assertEqual(report['review']['duplicates'], [])
        self.assertFalse(self.marker.exists())

    def test_default_registry_can_replace_sample_projects(self):
        from portal import review
        self.prepare()
        self.assertEqual(review.profiles({'example-client': self.pin}, core.DATA / 'projects', None), {})
        with self.assertRaises(ValueError):
            review.profiles({'example-client': self.pin}, self.registry, core.DATA / 'reviews')

    def test_exact_controls_and_imports_through_replay(self):
        self.prepare()
        (self.clone / 'bindings.py').write_text('''def send(): pass
def bind(widget):
    from missing import send
    widget.connect("clicked", send)
    send()
def wire(a, b):
    a.connect("clicked", send); b.connect("clicked", send)
def imported(widget):
    from other import deliver as send
    widget.connect("clicked", send)
    send()
''')
        (self.clone / 'other.py').write_text('def deliver(): pass\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'control fixture')
        self.git('tag', 'v4')
        self.add[self.add.index('v3')] = 'v4'
        self.registry = self.base / 'new-registry'
        self.report = self.base / 'new-site' / self.report.relative_to(self.site)
        self.site = self.base / 'new-site'
        self.add[self.add.index('--registry') + 1] = self.registry
        self.cli(*self.add, '--out', self.site)
        report = core.read(self.report)
        index = report['review']
        events = index['events'][:4]
        ids = {fn['name']: i for i, fn in enumerate(index['functions'])}
        self.assertEqual([e['target'] for e in events], [None, ids['send'], ids['send'], ids['deliver']])
        self.assertIsNone(index['functions'][ids['bind']]['calls'][-1][2])
        self.assertEqual(index['functions'][ids['imported']]['calls'][-1][2], ids['deliver'])
        self.assertNotEqual(events[1]['span'], events[2]['span'])
        policy = self.base / 'controls'
        policy.mkdir()
        feature = dict(title='First', criteria=['Send'], steps=[['bindings.py', 'wire', 7, 'First']])
        pin = report['project']
        spec = dict(repo=pin['repo'], commit=pin['commit'], goal='Controls', features=[feature], decisions=[])
        target = policy / 'example-client.json'
        args = ['--registry', self.registry, '--git', 'example-client=' + str(self.clone), '--reviews', policy]
        for exact in (False, True):
            if exact:
                feature['event_refs'] = {'0': events[1]['id']}
            target.write_bytes(core.encode(spec))
            self.cli('build', *args, '--out', self.site)
            self.cli('check', *args, '--site', self.site, '--replay')
            result = core.read(self.report)['review']
            self.assertEqual(result['ambiguous'], [] if exact else [1, 2])
            self.assertEqual(1 in result['unassigned'], not exact)
            self.assertIn(2, result['unassigned'])
        for bad in (events[0]['id'], events[1]['id'] + '0'):
            feature['event_refs'] = {'0': bad}
            target.write_bytes(core.encode(spec))
            self.cli('build', *args, '--out', self.site, fail=True)
        self.assertFalse(self.marker.exists())

    def test_scope_and_occurrence_controls(self):
        from portal import review_scan
        unit = review_scan._parse('example.py', b'''def send(): pass
def outer():
    import client as send
    def inner():
        send()
def replaced():
    send()
    send = unknown
def direct():
    send(); send()
def unrelated():
    database.connect("localhost", send)
def indirect():
    global send
    send()
''')
        functions, events = [], []
        review_scan._link(functions, events, 0, unit)
        self.assertFalse(events)
        by_name = {f['name']: f for f in functions}
        for name in ('outer.inner', 'replaced', 'indirect'):
            self.assertIsNone(by_name[name]['calls'][0][2])
        self.assertEqual(by_name['direct']['spans'], [[4, 10, 10], [12, 10, 18]])
        unit = review_scan._parse('example.c', 'void f(void) { /* é */ a(); b(\n 1); }'.encode())
        self.assertEqual(unit.functions[0]['spans'], [[24, 1, 27], [29, 2, 3]])

    def test_unstable_bindings_do_not_fall_back_to_local_spelling(self):
        from portal import review_scan
        for source in (
            'from plugin import *\nbutton.clicked.connect(send)',
            'def wire():\n    exec(code)\n    button.clicked.connect(send)',
            'def wire():\n    import plugin as send\n    button.clicked.connect(send)',
            'def wire():\n    button.clicked.connect(lambda send: send())',
            'def outer(send):\n    def inner():\n        nonlocal send\n        button.clicked.connect(send)',
            'class A:\n    def send(self): pass\n    def wire(self):\n        self = other\n        button.clicked.connect(self.send)',
        ):
            with self.subTest(source=source):
                unit = review_scan._parse('example.py', ('def send(): pass\n' + source).encode())
                functions, events = [], []
                review_scan._link(functions, events, 0, unit)
                self.assertEqual([e['target'] for e in events], [None])

    def test_event_identity_binds_revision_span_and_target(self):
        from portal import review_scan
        self.prepare()
        event = self.data['events'][0]
        commit = self.pin['commit']
        for field, value in (('target', None), ('span', [0, event['line'], 1]), ('callback', 'other')):
            self.assertNotEqual(review_scan.event_id(commit, {**event, field: value}), event['id'])
        self.assertNotEqual(review_scan.event_id('0' * 40, event), event['id'])
        event['target'] = None
        self.report.write_bytes(core.encode(self.saved))
        self.cli(*self.verify, fail=True)
