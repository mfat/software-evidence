"""Call sites reported by an AI scanner or a person: checked line by line, labelled, and never merged with a static scanner's."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from portal import core, qa_audit, qa_auto, qa_check, qa_config, qa_page, qa_reported
from portal import qa_protocol as protocol
from portal.qa_brief import brief
from tests.test_qa import empty
from tests.test_qa_auto import CODE, git

GO = ('package main\n'
      '\n'
      'func dial(host string) {\n'
      '\tconn, _ := net.Dial("tcp", host)\n'
      '\t// net.Dial("tcp", other) in a comment\n'
      '\t_ = conn\n'
      '}\n')
DIAL = '\tconn, _ := net.Dial("tcp", host)'


class Project(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.git = self.root / 'project'
        self.git.mkdir()
        (self.git / 'app.py').write_text(CODE)
        (self.git / 'tool.go').write_text(GO)
        git(self.git, 'init', '-q', '-b', 'main')
        git(self.git, 'add', '.')
        git(self.git, 'commit', '-qm', 'init')
        self.head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=self.git, check=True,
                                   capture_output=True, text=True).stdout.strip()
        self.req = protocol.request('outside/demo', None, self.head)
        (self.root / 'request.json').write_bytes(core.encode(self.req))
        (self.root / 'response.json').write_bytes(core.encode(empty(self.req)))

    def cli(self, *args, status=0):
        run = subprocess.run([sys.executable, '-m', 'portal', 'qa', *args, '--git', self.git], cwd=self.root,
                             env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1])),
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, status, run.stderr + run.stdout)
        return run.stdout

    def file(self, *sites, name='robo', kind='model', **more):
        reporter = dict(name=name, kind=kind)
        return dict(dict(schema=qa_reported.SCHEMA, repo='outside/demo', commit=self.head, reporter=reporter,
                         call_sites=list(sites or [dict(path='tool.go', line=4, text=DIAL, category='network')])), **more)

    def check(self, *files, reply=None):
        return qa_check.check(self.req, reply or empty(self.req), self.git, reported=list(files))


class Reported(Project):
    def test_a_missed_line_is_checked_labelled_and_counted_apart(self):
        plain = qa_check.check(self.req, empty(self.req), self.git)
        self.assertNotIn('reported', plain)
        report = self.check(self.file(dict(path='tool.go', line=4, text=DIAL, category='network', note='Opens a TCP connection.')))
        row, = report['reported']
        site, = row['call_sites']
        self.assertEqual((row['name'], row['kind'], row['left_out']), ('robo', 'model', []))
        self.assertEqual((site['question'], site['static_rules'], site['static_rules_total'], site['quoted']),
                         ('network', [], 0, False))
        # Never merged: the static scanners' numbers are the same with and without the reported line.
        self.assertEqual(plain['answers'], report['answers'])
        self.assertEqual(plain['scanners'], report['scanners'])
        page = qa_page.render(report)
        self.assertIn('id="reported"', page)
        self.assertIn('AI scanner · robo', page)
        self.assertIn('No static scanner that ran found this line.', page)
        self.assertIn('No statement explains this line yet.', page)
        self.assertIn('It did not check that the line is the kind of call it is said to be.', page)
        self.assertIn('Opens a TCP connection.', page)
        self.assertNotIn('id="reported"', qa_page.render(plain))
        short = brief(report)['reported_call_sites']
        self.assertEqual([(s['path'], s['line'], s['source'], s['reporter']) for s in short],
                         [('tool.go', 4, 'ai_scanner', 'robo')])

    def test_a_line_a_static_scanner_also_found_says_so_and_a_statement_closes_it(self):
        reply = empty(self.req)
        a = next(a for a in reply['answers'] if a['id'] == 'processes')
        line = '    subprocess.run(["echo", "hi"])'
        a.update(status='found', claims=[dict(answer='It starts echo.', citations=[
            dict(path='app.py', start=10, end=10, text=line)])])
        report = self.check(self.file(dict(path='app.py', line=10, text=line, category='process'),
                                      name='ada', kind='human'), reply=reply)
        site, = report['reported'][0]['call_sites']
        self.assertTrue(site['static_rules_total'])
        self.assertTrue(site['quoted'])
        page = qa_page.render(report)
        self.assertIn('Person · ada', page)
        self.assertIn('Also found this line', page)
        self.assertIn('A statement quotes this line.', page)
        self.assertEqual(brief(report)['reported_call_sites'][0]['source'], 'person_self_declared')

    def test_lines_that_do_not_read_as_quoted_are_left_out_and_counted(self):
        report = self.check(self.file(
            dict(path='tool.go', line=4, text=DIAL.strip(), category='network'),      # lookalike: indentation differs
            dict(path='tool.go', line=5, text=DIAL, category='network'),              # the comment line, wrong text
            dict(path='tool.go', line=99, text=DIAL, category='network'),
            dict(path='missing.go', line=1, text=DIAL, category='network'),
            dict(path='tool.go', line=4, text=DIAL, category='process')))
        row, = report['reported']
        self.assertEqual([s['category'] for s in row['call_sites']], ['process'])
        self.assertEqual([s['reason'] for s in row['left_out']],
                         ['The line does not read as quoted', 'The line does not read as quoted', 'The file has fewer lines',
                          'The file is not in this version or is not readable text'])
        page = qa_page.render(report)
        self.assertIn('4 reported call sites left out', page)
        self.assertEqual(qa_reported.totals(report['reported']), (1, 1, 4))

    def test_the_tool_cannot_tell_a_comment_from_a_call_and_says_so(self):
        # A control for the limit: a comment line that reads as quoted is accepted, under the reporter's label.
        comment = '\t// net.Dial("tcp", other) in a comment'
        report = self.check(self.file(dict(path='tool.go', line=5, text=comment, category='network')))
        self.assertEqual(len(report['reported'][0]['call_sites']), 1)
        self.assertIn('It did not check', qa_reported.CHECKED)

    def test_malformed_files_are_refused(self):
        good = dict(path='tool.go', line=4, text=DIAL, category='network')
        bad = [self.file(dict(good, category='magic')), self.file(dict(good, text=DIAL + '\nmore')),
               self.file(dict(good, line=0)), self.file(dict(good, line=True)), self.file(dict(good, path='../x')),
               self.file(good, good), self.file(dict(good, rule='x')), self.file(dict(good, note='')),
               self.file(name='Robo'), self.file(kind='none'), self.file(schema='other'),
               self.file(commit='0' * 40), self.file(repo='other/demo'), self.file(extra=1),
               dict(self.file(), call_sites=[])]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.check(data)
        with self.assertRaisesRegex(ValueError, 'same reporter'):
            self.check(self.file(), self.file())

    def test_two_reporters_stay_side_by_side(self):
        report = self.check(self.file(), self.file(name='ada', kind='human'))
        self.assertEqual([(r['name'], r['kind']) for r in report['reported']], [('robo', 'model'), ('ada', 'human')])
        page = qa_page.render(report)
        self.assertIn('AI scanner · robo', page)
        self.assertIn('Person · ada', page)


class Command(Project):
    def test_report_site_copies_the_line_and_build_shows_it(self):
        out = self.cli('report-site', 'outside/demo', 'tool.go:4', 'network', '--name', 'robo', '--model', 'test-model',
                       '--note', 'Opens a TCP connection.')
        self.assertIn('AI scanner robo', out)
        data = protocol.load(self.root / 'reported.json')
        self.assertEqual(data['call_sites'], [dict(path='tool.go', line=4, text=DIAL, category='network',
                                                   note='Opens a TCP connection.')])
        self.assertEqual(data['reporter'], dict(name='robo', kind='model', version='test-model'))
        self.cli('report-site', 'outside/demo', 'app.py:10', 'process', '--name', 'robo')
        self.assertEqual(len(protocol.load(self.root / 'reported.json')['call_sites']), 2)
        # One file per reporter, real lines and known categories only.
        self.cli('report-site', 'outside/demo', 'app.py:10', 'process', '--name', 'ada', '--person', status=1)
        self.cli('report-site', 'outside/demo', 'app.py:999', 'process', '--name', 'robo', status=1)
        self.cli('report-site', 'outside/demo', 'app.py:10', 'magic', '--name', 'robo', status=1)
        self.cli('report-site', 'outside/demo', 'app.py:3', 'process', '--name', 'robo', status=1)   # an empty line
        self.cli('report-site', 'outside/demo', 'app.py:10', 'process', '--name', 'ada', '--person', '--model', 'x',
                 '--out', 'ada.json', status=1)
        self.cli('build', '--reported', 'reported.json')
        report = json.loads((self.root / 'qa-review' / 'report.json').read_text())
        self.assertEqual(len(report['reported'][0]['call_sites']), 2)
        self.assertIn('model name self-reported', (self.root / 'qa-review' / 'index.html').read_text())
        checked = json.loads(self.cli('check', '--reported', 'reported.json'))
        self.assertEqual(checked['reported'], report['reported'])

    def test_entries_are_checked_again_after_the_code_changes(self):
        self.cli('report-site', 'outside/demo', 'tool.go:4', 'network', '--name', 'ada', '--person')
        (self.git / 'tool.go').write_text('package main\n' + GO)
        git(self.git, 'commit', '-qam', 'shift')
        new = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=self.git, check=True, capture_output=True, text=True).stdout.strip()
        # The old file names the old commit. A build at the old request still accepts it.
        self.cli('build', '--reported', 'reported.json')
        out = self.cli('report-site', 'outside/demo', 'tool.go:5', 'network', '--name', 'ada', '--person', '--commit', new)
        self.assertIn('dropped tool.go:4', out)
        data = protocol.load(self.root / 'reported.json')
        self.assertEqual((data['commit'], [s['line'] for s in data['call_sites']]), (new, [5]))
        # A file for another commit is refused, and a stale quote fails the build visibly.
        self.cli('build', '--reported', 'reported.json', '--out', 'again', status=1)
        stale = self.file(dict(path='tool.go', line=1, text=DIAL, category='network'))
        (self.root / 'stale.json').write_bytes(core.encode(stale))
        self.cli('build', '--reported', 'stale.json', '--out', 'stale-site', status=2)


class Audit(Project):
    def levels(self, result, level='difference'):
        return [r['what'] for r in result['findings'] if r['level'] == level]

    def test_an_honest_report_repeats_and_an_edited_one_does_not(self):
        published = json.loads(core.encode(self.check(self.file())))
        result = qa_audit.audit(published, self.git)
        self.assertEqual(result['differences'], 0, result['findings'])
        self.assertTrue(any(w.startswith('1 call site reported by an AI scanner or a person')
                            for w in self.levels(result, 'cannot_check')))
        edited = json.loads(core.encode(published))
        edited['reported'][0]['call_sites'][0]['text'] = 'something else'
        self.assertIn('1 call site reported by "robo": the quoted line is not in this version',
                      self.levels(qa_audit.audit(edited, self.git)))
        claimed = json.loads(core.encode(published))
        claimed['reported'][0]['call_sites'][0].update(static_rules=['python.x'], static_rules_total=1)
        self.assertTrue(any('disagree on whether a static scanner found this line' in w
                            for w in self.levels(qa_audit.audit(claimed, self.git))))
        broken = json.loads(core.encode(published))
        broken['reported'] = [dict(name='robo')]
        self.assertEqual(self.levels(qa_audit.audit(broken, self.git)), ['The published review could not be repeated'])


class Hosted(Project):
    CONFIG = '[[ai_scanners]]\nname = "my-agent"\nrun = "manual"\n'

    def config(self):
        import tomllib
        return qa_config.parse(tomllib.loads(self.CONFIG))

    def save(self, data):
        folder = self.git / qa_auto.FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        (self.git / qa_auto.reported_path('my-agent')).write_bytes(core.encode(data))
        git(self.git, 'add', '-A')
        git(self.git, 'commit', '-qm', 'report')

    def test_a_committed_file_is_used_and_always_labelled_as_an_ai_scanner(self):
        self.save(self.file(name='someone', kind='human'))
        status, text = qa_auto.auto('outside/demo', self.git, self.config(), self.root / 'site')
        self.assertEqual(status['reported_call_sites'], dict(shown=1, not_found_by_a_static_scanner=1, left_out=0, not_used=[]))
        self.assertIn('Call sites reported by an AI scanner: 1 shown', text)
        report = json.loads((self.root / 'site' / 'report.json').read_text())
        self.assertEqual((report['reported'][0]['name'], report['reported'][0]['kind']), ('my-agent', 'model'))
        page = (self.root / 'site' / 'index.html').read_text()
        self.assertIn('AI scanner · my-agent', page)
        self.assertNotIn('Person · someone', page)
        self.assertTrue((self.root / 'site' / 'reported-my-agent.json').is_file())
        self.assertEqual(qa_audit.audit(report, self.git)['differences'], 0)

    def test_a_file_for_older_code_or_a_broken_one_is_not_used_and_the_page_says_why(self):
        self.save(self.file())
        (self.git / 'tool.go').write_text(GO + '// changed\n')
        git(self.git, 'commit', '-qam', 'change')
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(), self.root / 'site')
        self.assertEqual(status['reported_call_sites']['shown'], 0)
        self.assertIn('older version', status['reported_call_sites']['not_used'][0]['reason'])
        page = (self.root / 'site' / 'index.html').read_text()
        self.assertIn('Reported call sites not used', page)
        self.assertNotIn('id="reported"', page)
        (self.git / qa_auto.reported_path('my-agent')).write_text('{"schema": 1}')
        git(self.git, 'commit', '-qam', 'break')
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(), self.root / 'site2')
        self.assertIn('not in the expected form', status['reported_call_sites']['not_used'][0]['reason'])

    def test_no_file_changes_nothing(self):
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(), self.root / 'site')
        self.assertNotIn('reported_call_sites', status)


if __name__ == '__main__':
    unittest.main()
