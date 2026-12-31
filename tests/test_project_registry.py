"""Exercise new project pins and Git replay without fetching or running an application."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import os
import shutil
import subprocess

from portal import projects, refresh
from portal.core import decode, encode, sha

REPO = 'Example/Media_App'
TAG = 'stable/v1'
OID = 'a'*40


class Registry(TestCase):
    def setUp(self):
        self.routes = {
            '': dict(private=False,full_name=REPO,default_branch='next/release'),
            'releases/latest': dict(tag_name=TAG),
            'git/ref/tags/stable%2Fv1': dict(object=dict(type='tag',sha='b'*40)),
            'git/tags/'+'b'*40: dict(object=dict(type='commit',sha=OID)),
            'branches/next%2Frelease': dict(commit=dict(sha='c'*40)),
        }

    def get(self, repo, endpoint):
        self.assertEqual(repo,REPO)
        value = self.routes[endpoint]
        if isinstance(value,Exception):
            raise value
        return value

    def test_annotated_release_pin_does_not_follow_latest_or_moved_tag(self):
        p = projects.register(REPO,get=self.get)
        self.assertEqual(p,dict(id='media-app',name='Media_App',repo=REPO,roots=['.'],tag=TAG,commit=OID))
        self.routes['releases/latest'] = dict(tag_name='v2')
        self.routes['git/ref/tags/v2'] = dict(object=dict(type='commit',sha='d'*40))
        s = projects.observe(p,get=self.get)
        self.assertEqual((s['branch'],s['commit']),('next/release','c'*40))
        self.assertEqual((s['latest_tag'],s['latest_commit']),('v2','d'*40))
        self.assertEqual((p['tag'],p['commit']),(TAG,OID))
        self.routes['git/ref/tags/stable%2Fv1'] = dict(object=dict(type='commit',sha='d'*40))
        with self.assertRaisesRegex(ValueError,'Pinned tag moved'):
            projects.observe(p,get=self.get)

    def test_explicit_tag_without_published_release_and_unavailable_api(self):
        self.routes['releases/latest'] = refresh.NoRelease()
        with self.assertRaisesRegex(ValueError,'--tag'):
            projects.register(REPO,get=self.get)
        p = projects.register(REPO,get=self.get,tag=TAG)
        s = projects.observe(p,get=self.get)
        self.assertIsNone(s['latest_tag'])
        self.assertIsNone(s['latest_commit'])
        self.routes['releases/latest'] = ValueError('unavailable')
        with self.assertRaisesRegex(ValueError,'unavailable'):
            projects.observe(p,get=self.get)
        with patch('portal.refresh.build_opener') as opener:
            for endpoint,error in [('releases/latest',refresh.NoRelease),('branches/main',ValueError)]:
                opener.return_value.open.side_effect = HTTPError('about:blank',404,'missing',{},None)
                with self.assertRaises(error) as raised:
                    refresh.github(REPO,endpoint)
                self.assertIs(type(raised.exception),error)

    def test_invalid_names_and_pins_rejected_before_fetch(self):
        get = Mock(side_effect=AssertionError('unexpected GitHub request'))
        for repo in ['https://github.com/a/b','owner/-x.git','owner/..','a/b/c','-bad/name',
                     'a@b/c','a/b?param','a/b#c','a/b%2Fextra','a/b\n','a/b\\x']:
            with self.subTest(repo=repo),self.assertRaises(ValueError):
                projects.register(repo,get=get)
        get.assert_not_called()
        p = projects.register(REPO,get=self.get)
        bad = [dict(roots=r) for r in ([],['..'],['/etc'],['xx/./src'],['ab//cd'],['a','a'],
                                      ['.','code'],['a\\b'],['c:foo'],['z','a'])]
        bad.extend(dict(tag=t) for t in ['-flag','.hidden','a/../b','v1.lock','tag^{}','x%2Fy'])
        bad.extend([dict(id='../unsafe'),dict(name='unsafe\nname'),dict(commit='HEAD'),
                    dict(commit='a'*39),dict(command='extra'),dict(repo='git@example.invalid:x')])
        for edit in bad:
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                projects.observe(dict(p,**edit),get=get)

    def test_repository_owner_identity_and_visibility(self):
        for edit in [dict(private=True),dict(full_name='other/Media_App')]:
            self.routes[''].update(edit)
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                projects.register(REPO,get=self.get)
            self.routes['']['private'] = False
        self.routes['']['full_name'] = REPO
        self.routes['git/tags/'+'b'*40] = dict(object=dict(type='blob',sha=OID))
        with self.assertRaises(ValueError):
            projects.register(REPO,get=self.get)

    def test_file_registry_requires_identical_filename_and_id(self):
        p = projects.register(REPO,get=self.get,ident='media',roots=['src','lib'])
        self.assertEqual(p['roots'],['lib','src'])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                projects.registry(root)
            f = root/'media.json'
            f.write_bytes(encode(p))
            self.assertEqual(projects.registry(root),{'media':p})
            f.write_bytes(b'{"id":"media","id":"media"}')
            with self.assertRaisesRegex(ValueError,'Duplicate key'):
                projects.registry(root)
            f.write_bytes(encode(p))
            f.rename(root/'other.json')
            with self.assertRaises(ValueError):
                projects.registry(root)

    def test_remote_reader_only_fetches_requested_commit_ids(self):
        p = projects.register(REPO,get=self.get)
        s = projects.observe(p,get=self.get)
        with patch('portal.projects.git._git') as git:
            with projects.repository(p,s) as path:
                self.assertTrue(path.is_dir())
            self.assertFalse(path.exists())
        self.assertEqual([c.args[1] for c in git.call_args_list],['init','fetch'])
        fetch = git.call_args_list[1]
        self.assertEqual(fetch.args[-3:],('https://github.com/'+REPO+'.git',OID,s['commit']))
        self.assertIn('--no-recurse-submodules',fetch.args)
        self.assertTrue(fetch.kwargs['fetch'])


@skipUnless(shutil.which('git'),'Requires Git')
class LocalProjects(TestCase):
    @classmethod
    def git(cls,*args):
        env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1')
        return subprocess.check_output(['git','-c','user.name=Test','-c','user.email=test@example.invalid',
                                        *args],cwd=cls.root,env=env,text=True).strip()

    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.git('init','-q','--template=','--object-format=sha1')
        cls.marker = cls.root/'must-not-run'
        fixture = ('from pathlib import Path\nimport subprocess\n'
                   f'Path({str(cls.marker)!r}).write_text("executed")\n'
                   'subprocess.run(["SYNTHETIC"], shell=False)\n')
        for path,source in [('src/start.py',fixture),('src/obsolete.py',''),('src/tests/helper.py',fixture),
                            ('src/scripts/helper.py',fixture),('src/file.js',''),('entry.py',''),
                            ('src2/extra.py',fixture)]:
            file = cls.root/path
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text(source,encoding='utf-8')
        cls.git('add','--all')
        cls.git('commit','-qm','fixture')
        cls.git('tag','-a',TAG,'-m','pinned')
        cls.original = cls.git('rev-parse','HEAD')
        (cls.root/'src/start.py').write_text(fixture.replace('False','option'),encoding='utf-8')
        (cls.root/'src/obsolete.py').unlink()
        (cls.root/'src/app.c').write_text('void f(void) { kill(pid, 0); }',encoding='utf-8')
        cls.git('add','--all')
        cls.git('commit','-qm','new version')
        cls.changed = cls.git('rev-parse','HEAD')
        (cls.root/'src/start.py').write_text('uncommitted = True',encoding='utf-8')
        cls.project = projects.register(REPO,local=cls.root,tag=TAG,roots=['src','entry.py'])
        cls.snapshot = projects.observe(cls.project,local=cls.root)
        cls.report = projects.collect(cls.project,cls.snapshot,local=cls.root)

    def test_local_config_release_and_dirty_branch(self):
        self.assertEqual((self.project['commit'],self.snapshot['commit']),(self.original,self.changed))
        self.assertEqual(self.snapshot['branch'],'HEAD')
        self.assertIsNone(self.snapshot['latest_tag'])
        self.assertEqual(self.report['changes'],dict(added=['src/app.c'],removed=['src/obsolete.py'],
                                                     modified=['src/start.py']))
        self.assertEqual([f['path'] for f in self.report['release']['files']],
                         ['entry.py','src/file.js','src/obsolete.py','src/start.py'])
        self.assertEqual(self.report['runtime'],'not_run')
        self.assertEqual(self.report['declaration'],'not_issued')
        self.assertNotIn(b'SYNTHETIC',encode(self.report))
        self.assertFalse(self.marker.exists())
        with self.assertRaisesRegex(ValueError,'--tag'):
            projects.register(REPO,local=self.root)
        wrong = dict(self.project,commit=self.changed)
        with self.assertRaisesRegex(ValueError,'tag mismatch'):
            projects.observe(wrong,local=self.root)

    def test_full_and_individual_git_replay(self):
        report = decode(encode(self.report))
        result = projects.verify(report,'media-app',local=self.root)
        self.assertEqual(result['git'],'match')
        self.assertEqual(result['sha256'],sha(encode(report)))
        for label in ('release','branch'):
            row = next(c for c in report[label]['calls'] if c['symbol']=='subprocess.run')
            self.assertEqual(row['observation'] is None,label=='branch')
            result = projects.verify(report,'media-app',local=self.root,ident=row['id'])
            self.assertEqual((result['revision'],result['call'],result['commit']),
                             (label,row,report[label]['commit']))
        self.assertFalse(self.marker.exists())
        for key,ident in [('other',None),('media-app','0'*64)]:
            with self.assertRaises(ValueError):
                projects.verify(report,key,local=self.root,ident=ident)

    def test_git_replay_rejects_an_internally_consistent_but_incomplete_report(self):
        report = deepcopy(self.report)
        report['release']['files'].pop(0)  # entry.py has no calls
        for k in ('read','files'):
            report['release']['counts'][k] -= 1
        report['changes']['added'].insert(0,'entry.py')
        projects.validate(report)
        with self.assertRaisesRegex(ValueError,'differs from Git'):
            projects.verify(report,'media-app',local=self.root)

    def test_report_derived_values_scope_and_commit_binding(self):
        for key,edit in [('changes',dict(removed=[])),('snapshot',dict(commit=self.original)),
                         ('project',dict(roots=['src'])),('snapshot',dict(checked_at='2020-01-01')),
                         ('release',dict(commit='f'*40)),('scope',dict(extensions=['.py']))]:
            report = deepcopy(self.report)
            report[key].update(edit)
            with self.subTest(key=key,edit=edit),self.assertRaises(ValueError):
                projects.validate(report)
        with self.assertRaises(ValueError):
            projects.validate(dict(self.report,runtime='pass'))
