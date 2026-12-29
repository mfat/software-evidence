"""Literal stream modes are source observations only. No compiler is needed."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from portal import c_facts, c_inventory, generated, projects, project_scan
from portal.core import encode
from tests.test_project_scan import entry


class PortableFileModes(TestCase):
    def scan(self, body):
        raw = ('void read_data(void) {\n' + body + '\n}').encode()
        return project_scan.scan('example', 'a'*40, [entry('lib/data.c', raw)])

    def test_literal_modes_bind_only_to_the_matching_call_and_hide_the_path(self):
        report = self.scan('''fopen("SYNTHETIC-INPUT", "r"); fopen(path, mode);
            fopen(data.file, /* input */ "rb");
            fopen(file, "w"); fopen(data->file, "wb");
            fopen(file, "a"); fopen(file,
                "ab");''')
        calls = report['calls']
        self.assertEqual([r['observation']['id'] if r['observation'] else None for r in calls],
                         ['c.fopen.read', None, 'c.fopen.read', 'c.fopen.write',
                          'c.fopen.write', 'c.fopen.append', 'c.fopen.append'])
        self.assertEqual((calls[-1]['line'], calls[-1]['end']), (5, 6))
        self.assertNotIn(b'SYNTHETIC-INPUT', encode(report))
        self.assertEqual(report['counts']['unresolved'], 1)

    def test_uncertain_expressions_remain_visible_without_inheriting_a_mode(self):
        for args in ('path, "r+"', 'path, "w+"', 'path, "ab+"', 'path, "rt"', 'path, "rb" "x"',
                     'path, cond ? "r" : "w"', 'path, MODE', 'path, wrap("r")', 'path, L"r"',
                     'path, "r", extra', 'path, "a" + off', 'path, ("w")', 'path, "read"',
                     'lookup("w", file), "r"', 'paths[0], "r"', ', "r"', 'path,\n#if OPTION\n"r"\n#endif\n'):
            with self.subTest(args=args):
                row, = self.scan(f'fopen({args});')['calls']
                self.assertIsNone(row['observation'])
        report = self.scan('''/* fopen(path, "w"); */
            const char *text = "fopen(path, \\"w\\")";
            #define LOOKS_REAL() fopen(path, "r")
            other->fopen(path, "r"); sizeof(fopen(path, "r"));
            fdopen(path, "r"); g_fopen(path, "r");''')
        self.assertEqual([r['symbol'] for r in report['calls']], ['fdopen', 'g_fopen'])
        self.assertEqual(report['counts']['matched'], 0)

    def test_coordinates_category_and_curated_rules(self):
        source = 'void f(void) { fopen(path, "r"); }'
        call, = c_inventory.scan('lib/data.c', source)
        self.assertEqual(c_facts.facts(source, [call]), {})
        self.assertTrue(c_facts.FOPEN_FACTS.keys().isdisjoint(generated.RULES))
        for change in (dict(line=2), dict(end=2), dict(column=1), dict(category='file-write'),
                       dict(symbol='fdopen')):
            self.assertEqual(c_facts.facts(source, [dict(call, **change)], portable=True), {})

    @skipUnless(shutil.which('git'), 'Requires Git')
    def test_tagged_project_replays_without_compiling_or_importing_targets(self):
        root = Path(self.enterContext(TemporaryDirectory()))

        def git(*args):
            subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                            *args], check=True, cwd=root)

        git('init', '-q', '--template=', '--object-format=sha1')
        marker = root / 'executed'
        (root / 'setup.py').write_text(f'from pathlib import Path\nPath({str(marker)!r}).touch()\n')
        source = root / 'log.c'
        source.write_text('void log_entry(void) { fopen(out, "a"); }')
        git('add', '--all')
        git('commit', '-qm', 'fixture')
        git('tag', 'v1')
        source.write_text('void log_entry(void) { fopen(out, mode); }')
        git('commit', '-qam', 'change mode')
        run = subprocess.run

        def only_git(argv, **kwargs):
            self.assertEqual(Path(argv[0]).stem, 'git')
            return run(argv, **kwargs)

        with patch.object(subprocess, 'run', only_git):
            project = projects.register('example/recorder', tag='v1', local=root)
            report = projects.collect(project, projects.observe(project, local=root), local=root)
            call, = report['release']['calls']
            self.assertEqual(call['observation']['id'], 'c.fopen.append')
            self.assertIsNone(report['branch']['calls'][0]['observation'])
            self.assertEqual(projects.verify(report, 'recorder', root)['git'], 'match')
            check = projects.verify(report, 'recorder', root, call['id'])
            self.assertEqual(check['call'], call)
            self.assertEqual(check['runtime'], 'not_run')
        self.assertFalse(marker.exists())
