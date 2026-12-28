"""The generated test reader counts input combinations separately from release questions."""
from html import escape
from itertools import product
from unittest import TestCase

from portal import matrix_page
from portal.core import DATA, decode, encode, read


def sample():
    suites = read(DATA/'generated-tests.json')
    for suite in suites.values():
        axes = [range(len(axis['values'])) for axis in suite['axes']]
        suite['cases'] = [dict(inputs=list(indices), outcome='pass') for indices in product(*axes)]
    return dict(origin=dict(repo='mfat/software-evidence', revision='d'*40, run=100, attempt=2,
                            job='probes'), suites=suites)


class MatrixPage(TestCase):
    def setUp(self):
        self.report = sample()
        self.suites = self.report['suites']

    def test_combinations_controls_sources_and_replay(self):
        html = matrix_page.render(self.report).decode()
        self.assertIn('338 of 338 input combinations passed', html)
        self.assertIn('across 33 code locations', html)
        self.assertIn('Browse 188 inputs at 19 code locations', html)
        self.assertIn('Browse 150 inputs at 14 code locations', html)
        self.assertEqual(html.count('<th scope="row">'), 338)
        self.assertEqual(html.count('Only the first input changes.'), 33)
        self.assertIn('Compare rows 1 and 7.', html)
        self.assertIn('href="index.html"', html)
        self.assertIn('href="generated.json"', html)
        self.assertIn('/actions/runs/100/attempts/2"', html)
        self.assertNotIn('<script', html)
        self.assertIn("default-src 'none'", html)
        self.assertEqual(matrix_page.render(decode(encode(self.report))).decode(), html)
        for app in ('sshpilot', 'flickterm'):
            self.assertIn(f'href="#{app}"', html)
            self.assertIn(f'<section id="{app}">', html)
            self.assertIn(f'python3 -B -m portal.matrix --project {app} --git ../{app}', html)
        for key, s in self.suites.items():
            self.assertIn(f'<article id="{key}">', html)
            self.assertIn(f'/blob/{"d"*40}/{s["driver"]}"', html)
            self.assertIn(f'../architecture/index.html#{s["project"]}/release/{s["record"]}', html)
            a, b = s['lines']
            self.assertIn(f'/{s["project"]}/blob/{s["commit"]}/{s["path"]}#L{a}-L{b}', html)
            for value in [s['question'], s['method'], s['limit'], *s['facts']]:
                self.assertIn(escape(value), html)
            for axis in s['axes']:
                self.assertIn(escape(axis['name']), html)
                for value in axis['values']:
                    self.assertIn(f'<td>{escape(value)}</td>', html)

    def test_local_checks_and_simulations_have_separate_totals_and_links(self):
        html = matrix_page.render(self.report).decode()
        self.assertIn('<div id="integration"><h2>Local integration tests</h2>', html)
        self.assertIn('102 of 102 passed</strong> at 13 code locations', html)
        self.assertIn('236 of 236 passed</strong> at 20 code locations', html)
        self.assertEqual(html.count('class="kind">Local integration · '), 13)
        self.assertEqual(html.count('class="kind">Simulation<'), 20)
        for app, local, simulated in [('sshpilot', 74, 114), ('flickterm', 28, 122)]:
            for mode, count in [('integration',local), ('simulation',simulated)]:
                self.assertIn(f'href="#{app}-{mode}"', html)
                self.assertIn(f'id="{app}-{mode}"', html)
                self.assertIn(f'<span>{count} of {count} passed</span>', html)
            self.assertIn(f'--project {app} --git ../{app} --integration-only</code>', html)
            self.assertIn(f'--project {app} --git ../{app}</code>', html)
        for item in ('Linux', 'Python 3.12', 'cc', 'pkg-config', 'GLib/GIO development files',
                     'dbus-run-session', 'OpenSSH client', 'Private D-Bus session', 'Local sockets'):
            self.assertIn(item, html)

    def test_failed_integration_has_no_finding_or_effect_on_simulation_count(self):
        suite = self.suites['guardbegin']
        suite['cases'][0]['outcome'] = 'error'
        html = matrix_page.render(self.report).decode()
        self.assertIn('337 of 338 input combinations passed', html)
        self.assertIn('101 of 102 passed</strong> at 13 code locations', html)
        self.assertIn('<span>27 of 28 passed</span>', html)
        self.assertIn('236 of 236 passed</strong> at 20 code locations', html)
        self.assertEqual(html.count('Finding withheld.'), 1)
        self.assertIn('>Run error</span>', html)
        for fact in suite['facts']:
            self.assertNotIn(escape(fact), html)
        for fact in self.suites['guardend']['facts']:
            self.assertIn(escape(fact), html)

    def test_simulation_only_data_makes_no_integration_claim(self):
        self.report['suites'] = {n:s for n,s in self.suites.items() if 'integration' not in s}
        html = matrix_page.render(self.report).decode()
        self.assertIn('236 of 236 input combinations passed', html)
        self.assertNotIn('id="integration"', html)
        self.assertNotIn('--integration-only', html)
        self.assertNotIn('Local integration', html)

    def test_reject_unsupported_or_mislabeled_methods(self):
        for key, field, value in [('registry', 'integration', 'openssh'),
                                  ('shortcutbus', 'integration', 'guard'),
                                  ('guardbegin', 'driver', 'probes/integration_other.c'),
                                  ('guardend', 'integration', '<script>'),
                                  ('tcpwrite', 'integration', None)]:
            report = sample()
            report['suites'][key][field] = value
            with self.subTest(key=key, field=field), self.assertRaises(ValueError):
                matrix_page.render(report)
        del self.suites['shortcutbus']['integration']
        with self.assertRaises(ValueError):
            matrix_page.render(self.report)

    def test_faults_show_rows_and_withhold_only_that_finding(self):
        for name, outcome in [('registry', 'fail'), ('rescan', 'error')]:
            self.suites[name]['cases'][-1]['outcome'] = outcome
        html = matrix_page.render(self.report).decode()
        self.assertIn('336 of 338 input combinations passed', html)
        self.assertEqual(html.count('Finding withheld.'), 2)
        self.assertEqual(html.count('<details open>'), 2)
        self.assertIn('>Failed</span>', html)
        self.assertIn('>Run error</span>', html)
        for key, suite in self.suites.items():
            for fact in suite['facts']:
                self.assertEqual(escape(fact) in html, key not in ('registry', 'rescan'))

    def test_escape_input_labels_and_discard_extra_fields(self):
        suite = self.suites['registry']
        suite['axes'][0]['values'][0] = '<script>alert(1)</script>'
        suite['question'] = 'A < B & C?'
        suite['cases'][0]['log'] = 'EXCLUDED'
        html = matrix_page.render(self.report).decode()
        self.assertNotIn('<script', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('A &lt; B &amp; C?', html)
        self.assertNotIn('EXCLUDED', html)

    def test_reject_bad_links_outcomes_and_indices(self):
        for field, value in [('driver', '../wrong.py'), ('commit', 'wrong'),
                             ('record', 'a"*'), ('path', 'src/../../test.py')]:
            report = sample()
            report['suites']['registry'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                matrix_page.render(report)
        for edit in [dict(inputs=[-1, 0, 1]), dict(inputs=[0, 0, True]), dict(inputs=[1]),
                     dict(inputs=[0, 0, 7]), dict(outcome='unknown')]:
            report = sample()
            report['suites']['registry']['cases'][0].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                matrix_page.render(report)
