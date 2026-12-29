"""The source inventory stays separate from any opt-in release function tests."""
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, core, project_scan, project_site, projects
from tests.test_behavior_plan import entry


PYTHON = entry('lib/example.py', '''raise AssertionError("never import")
def accepts(value):
    return value.startswith(("http://", "https://"))
''')
C = entry('lib/reader.c', 'int main(void) { return 0; }')
HEADER = entry('lib/reader.h', 'int read_input(void);')
TIME = '2026-12-29T12:00:00+00:00'


class RuntimeScope(TestCase):
    def site(self, sources, *, measured=False, nested=False):
        project = dict(id='demo', name='Demonstration', repo='other/demo',
                       tag='v1', commit='a'*40, roots=['lib'])
        snapshot = dict(branch='HEAD', commit=project['commit'], checked_at=TIME,
                        latest_tag=None, latest_commit=None)
        scan = project_scan.scan('demo', project['commit'], sources)
        report = projects.assemble(project, snapshot, scan, scan)
        tests = {}
        if measured:
            plan = behavior.discover(project, sources)
            # Synthetic outcomes include a failed prediction. No worker runs here.
            states = ['F' + 'P'*(len(t['cases'])-1) for t in plan['targets']]
            result = dict(plan_sha256=core.sha(core.encode(plan)), states=states)
            tests['demo'] = behavior.report(plan, result, observed_at=TIME)
        with patch.object(behavior, 'execute', side_effect=AssertionError('Ran a project')):
            files = project_site.render({'demo': report}, nested=nested, tests=tests)
        scope = core.decode(files['catalog.json'])['projects']['demo']['runtime_scope']
        self.assertIs(scope['source_scan_executed_target'], False)
        self.assertIs(scope['c_compiled'], False)
        self.assertIs(scope['c_executed'], False)
        self.assertEqual(scope['python_functions_selected'], int(measured))
        self.assertEqual(core.decode(files['demo/report.json'])['runtime'], 'not_run')
        pages = [files[path].decode() for path in ('index.html', 'demo/index.html')]
        return scope['release_languages'], pages

    def test_c_only_and_header_only_publish_no_python_test_recipe(self):
        for sources in ([C, HEADER], [HEADER]):
            langs, pages = self.site(sources)
            self.assertEqual(langs, ['c'])
            self.assertIn('does not imply endorsement', pages[0])
            for page in pages:
                self.assertIn('C source only.', page)
                self.assertIn('did not compile or run C code', page)
                self.assertIn('Runtime behavior is untested.', page)
                self.assertNotIn('behavior candidates', page)
                self.assertNotIn('behavior.html', page)

    def test_source_scan_is_explicit_even_for_eligible_python_files(self):
        for sources in ([PYTHON], [C, PYTHON]):
            langs, pages = self.site(sources)
            self.assertIn('python', langs)
            for page in pages:
                self.assertIn('did not import or run', page)
                self.assertIn('Runtime behavior is untested.', page)
                self.assertNotIn('behavior.html', page)
            self.assertIn('behavior candidates', pages[1])

    def test_separate_results_never_credit_the_c_files_or_entire_program(self):
        for nested in (False, True):
            langs, pages = self.site([C, PYTHON], measured=True, nested=nested)
            self.assertEqual(langs, ['c', 'python'])
            for page in pages:
                self.assertIn('one selected Python function in isolation', page)
                self.assertIn('did not run the full application', page)
                self.assertIn('No C code was compiled or run', page)
                self.assertIn('Behavior tests · 9 of 10 passed', page)
                self.assertNotIn('Runtime behavior is untested.', page)

    def test_empty_or_unreadable_release_claims_no_coverage(self):
        for sources in ([], [('lib/unknown.py', 'f'*40, None, 'Binary content')]):
            langs, pages = self.site(sources)
            self.assertEqual(langs, [])
            for page in pages:
                self.assertIn('No readable release files.', page)
                self.assertNotIn('behavior candidates', page)
