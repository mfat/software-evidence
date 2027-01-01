"""The tool says which copy it is, and a reviewer can tell a changed copy from an official one."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from portal import core, tool
from tests.test_qa import Repo, empty


def git(root, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false',
                    *args], cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Copy(unittest.TestCase):
    """A small stand-in for a copy of the tool, with its own Git history and release list."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name) / 'tool'
        (self.base / 'portal').mkdir(parents=True)
        (self.base / 'handbook').mkdir()
        (self.base / 'portal' / 'scan.py').write_text('RULE = 1\n')
        (self.base / 'handbook' / 'start.html').write_text('<p>start</p>\n')
        (self.base / 'README.md').write_text('outside the fingerprint\n')
        git(self.base, 'init', '-q')
        git(self.base, 'add', '.')
        git(self.base, 'commit', '-qm', 'first')
        self.list = self.base / 'releases.json'

    def head(self):
        return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=self.base, check=True,
                              stdout=subprocess.PIPE).stdout.decode().strip()

    def release(self, version='1'):
        own = tool.fingerprint(self.base)
        self.list.write_bytes(core.encode(dict(schema=tool.SCHEMA, releases=[dict(version=version, sha256=own)])))
        return own

    def test_fingerprint_follows_covered_files_only(self):
        first = tool.fingerprint(self.base)
        self.assertEqual(first, tool.fingerprint_at(self.head(), self.base))
        # Control: files outside portal/ and handbook/, and caches, do not change it.
        (self.base / 'README.md').write_text('edited\n')
        (self.base / 'portal' / '__pycache__').mkdir()
        (self.base / 'portal' / '__pycache__' / 'scan.cpython-312.pyc').write_bytes(b'x')
        self.assertEqual(first, tool.fingerprint(self.base))
        # A one-character change to a rule, a renamed file and a new file each change it.
        (self.base / 'portal' / 'scan.py').write_text('RULE = 2\n')
        changed = tool.fingerprint(self.base)
        self.assertNotEqual(first, changed)
        (self.base / 'portal' / 'scan.py').write_text('RULE = 1\n')
        self.assertEqual(first, tool.fingerprint(self.base))
        (self.base / 'portal' / 'scan.py').rename(self.base / 'portal' / 'scan2.py')
        self.assertNotIn(tool.fingerprint(self.base), (first, changed))
        (self.base / 'portal' / 'scan2.py').rename(self.base / 'portal' / 'scan.py')
        (self.base / 'handbook' / 'extra.html').write_text('')
        self.assertNotEqual(first, tool.fingerprint(self.base))

    def test_identity_names_a_commit_only_when_nothing_was_changed(self):
        own = tool.identity(self.base, self.list)
        self.assertEqual(own, dict(sha256=tool.fingerprint(self.base), release=None, commit=self.head()))
        self.assertTrue(tool.valid(own))
        (self.base / 'portal' / 'scan.py').write_text('RULE = 2\n')
        self.assertIsNone(tool.identity(self.base, self.list)['commit'])
        git(self.base, 'checkout', '-q', '--', 'portal/scan.py')
        (self.base / 'portal' / 'added.py').write_text('')          # untracked file
        self.assertIsNone(tool.identity(self.base, self.list)['commit'])
        (self.base / 'portal' / 'added.py').unlink()
        mark = self.release('1.2')
        self.assertEqual(tool.identity(self.base, self.list), dict(sha256=mark, release='1.2', commit=self.head()))
        # A download without Git history still knows its release.
        shutil.rmtree(self.base / '.git')
        self.assertEqual(tool.identity(self.base, self.list), dict(sha256=mark, release='1.2', commit=None))

    def judge(self, stated):
        return tool.judge(stated, self.base, self.list)[:2]

    def test_reviewer_tells_official_changed_and_unknown_apart(self):
        mark = self.release()
        commit = self.head()
        self.assertEqual(self.judge(dict(sha256=mark, release='1', commit=None)),
                         ('note', 'The publisher states official release 1 of the tool'))
        # Not recorded, and malformed.
        self.assertEqual(self.judge(None)[0], 'cannot_check')
        self.assertEqual(self.judge(dict(sha256=mark))[0], 'difference')
        self.assertEqual(self.judge(dict(sha256='zz', release=None, commit=None))[0], 'difference')
        # An unreleased commit that the reviewer's copy has, with unchanged files.
        (self.base / 'portal' / 'scan.py').write_text('RULE = 3\n')
        git(self.base, 'commit', '-qam', 'second')
        later, second = tool.fingerprint(self.base), self.head()
        self.assertEqual(self.judge(dict(sha256=later, release=None, commit=second)),
                         ('note', f'The publisher states the unreleased tool at commit {second[:12]}'))
        # Lookalike: a real official commit is named, but the files that ran were different.
        other = core.sha(b'changed rules')
        self.assertEqual(self.judge(dict(sha256=other, release=None, commit=second)),
                         ('difference', 'The tool that made the published report was changed'))
        self.assertEqual(self.judge(dict(sha256=later, release=None, commit=commit))[0], 'difference')
        # Lookalike: a release number is claimed for files that are not that release.
        self.assertEqual(self.judge(dict(sha256=other, release='1', commit=None))[0], 'difference')
        # A commit the reviewer's copy does not have cannot be checked either way.
        self.assertEqual(self.judge(dict(sha256=other, release=None, commit='a' * 40))[0], 'cannot_check')
        # No release and no commit: unknown, unless it is byte for byte the reviewer's own copy.
        self.assertEqual(self.judge(dict(sha256=other, release=None, commit=None)),
                         ('difference', 'The published report was made by a changed or unknown version of the tool'))
        self.assertEqual(self.judge(dict(sha256=later, release=None, commit=None))[0], 'note')

    def test_release_list_is_strict(self):
        self.assertEqual(tool.releases(self.base / 'missing.json'), {})
        mark = self.release()
        self.assertEqual(tool.releases(self.list), {mark: '1'})
        for bad in (dict(schema=tool.SCHEMA, releases=[dict(version='1', sha256=mark)] * 2),
                    dict(schema=tool.SCHEMA, releases=[dict(version='v1', sha256=mark)]),
                    dict(schema='other', releases=[])):
            self.list.write_bytes(core.encode(bad))
            with self.assertRaisesRegex(ValueError, 'Malformed tool release list'):
                tool.releases(self.list)


class Tags(Copy):
    """A missing release tag belongs on the first commit that lists the release with matching files."""
    def test_missing_tag_is_placed_and_existing_tag_is_left_alone(self):
        from tools import tag_releases
        listed = 'releases.json'
        mark = self.release()
        git(self.base, 'add', listed)
        git(self.base, 'commit', '-qm', 'release 1')
        first = self.head()
        (self.base / 'README.md').write_text('later, outside the fingerprint\n')
        git(self.base, 'commit', '-qam', 'docs')
        self.assertEqual(tag_releases.find('1', mark, self.base, listed), first)
        self.assertEqual(tag_releases.missing(self.base, self.list, listed), ([('tool-1', first)], []))
        git(self.base, 'tag', 'tool-1', first)
        self.assertEqual(tag_releases.missing(self.base, self.list, listed), ([], []))
        # Lookalike: the list names a fingerprint that no commit's files have.
        self.list.write_bytes(core.encode(dict(schema=tool.SCHEMA, releases=[
            dict(version='1', sha256=mark), dict(version='2', sha256=core.sha(b'never built'))])))
        git(self.base, 'commit', '-qam', 'release 2 without its files')
        rows, problems = tag_releases.missing(self.base, self.list, listed)
        self.assertEqual(rows, [])
        self.assertEqual(len(problems), 1)
        self.assertIn('tool-2', problems[0])
        # A tag on another commit is reported and never moved.
        git(self.base, 'tag', '-f', 'tool-1', self.head())
        rows, problems = tag_releases.missing(self.base, self.list, listed)
        self.assertEqual(rows, [])
        self.assertTrue(any('Left as it is' in p for p in problems))


class Shipped(unittest.TestCase):
    def test_the_shipped_release_list_is_well_formed(self):
        self.assertTrue(all(isinstance(v, str) for v in tool.releases().values()))
        self.assertTrue(tool.valid(tool.current()))


class Report(unittest.TestCase):
    """Every review report, its short form and the audit carry the statement about the tool."""
    setUp, cli, check = Repo.setUp, Repo.cli, Repo.check

    def published(self):
        from portal.qa_check import check
        return check(self.req, empty(self.req), self.git)

    def test_report_page_and_brief_name_the_tool(self):
        from portal import qa_page
        from portal.qa_brief import brief
        report = self.published()
        self.assertEqual(report['tool'], tool.current())
        self.assertEqual(brief(report)['tool'], report['tool'])
        page = qa_page.render(report, {})
        self.assertIn('The tool that made this page', page)
        self.assertIn(report['tool']['sha256'], page)
        self.assertIn('do not rely on this line alone', page)
        old = dict(report)
        del old['tool']
        self.assertIn('does not say which version of the tool made it', qa_page.render(old, {}))

    def test_audit_reports_a_changed_tool_and_a_missing_statement(self):
        from portal import qa_audit
        honest = qa_audit.audit(json.loads(core.encode(self.published())), self.git)
        self.assertEqual(honest['differences'], 0, honest['findings'])
        self.assertEqual(honest['tool_here'], tool.current())
        self.assertIn('Your copy of the tool: ', qa_audit.summary(honest))
        forged = self.published()
        forged['tool'] = dict(sha256=core.sha(b'changed'), release=None, commit=None)
        result = qa_audit.audit(forged, self.git)
        self.assertIn('The published report was made by a changed or unknown version of the tool',
                      [r['what'] for r in result['findings'] if r['level'] == 'difference'])
        old = self.published()
        del old['tool']
        result = qa_audit.audit(old, self.git)
        self.assertEqual(result['differences'], 0)
        self.assertIn('The published report does not say which version of the tool made it',
                      [r['what'] for r in result['findings'] if r['level'] == 'cannot_check'])


if __name__ == '__main__':
    unittest.main()
