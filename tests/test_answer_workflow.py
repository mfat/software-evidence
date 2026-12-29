"""Only this publication's pinned answers can trigger a clean-clone replay."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import subprocess

from portal.core import BASE, encode, sha
from tools import replay_answers as audit


class AnswerWorkflow(TestCase):
    def setUp(self):
        self.project=dict(id='sample',name='Sample',repo='other/sample',
                          tag='v1',commit='b'*40,roots=['src'])
        self.where=dict(repo='example/evidence',revision='c'*40,run=189,attempt=2)
        self.ident='e'*64
        self.path='projects/sample/answer-'+self.ident
        self.target=dict(path='src/api.py',function='ready',contract='paired-examples')
        self.plan=dict(project=self.project,targets=[self.target])
        self.plans={'sample':self.plan}
        self.record=dict(origin=self.where,project=self.project,id=self.ident,
                         plan_sha256=sha(encode(self.plan)),source=self.target,
                         replay='never use a command supplied by the site')
        self.raw=encode(self.record)
        self.manifest=self.hashes(self.raw)

    def hashes(self,raw):
        return f"{sha(raw)}  {self.path}.json\n{'f'*64}  {self.path}.html\n"

    def test_isolated_reader_waits_for_live_integrity_and_uses_pinned_checkout(self):
        workflow=(BASE/'.github/workflows/pages.yml').read_text()
        build,job=workflow.split('\n  replay-answers:\n')
        self.assertIn('tests.test_project_answer',build)
        for suffix in ('json','html'):
            self.assertIn('projects/*/answer-*.'+suffix,build)
            self.assertIn('projects/*/path.'+suffix,build)
        self.assertIn('tools.check_paths --site',build)
        self.assertIn('    needs: [build, verify-live]',job)
        self.assertIn('    runs-on: ubuntu-24.04',job)
        self.assertIn('    permissions:\n      contents: read\n    steps:',job)
        self.assertRegex(job,r'uses: actions/checkout@[0-9a-f]{40} ')
        self.assertIn('persist-credentials: false',job)
        self.assertEqual(job.count('EXPECTED: ${{ needs.build.outputs.publication }}'),2)
        self.assertEqual(job.count('run: '),4)
        self.assertIn('tools.replay_release_trial --generator measurement-generator',job)
        self.assertIn('ref: 4b012cdab31b2194da982625900a7d0cb1fb9997',job)
        self.assertEqual(job.count('persist-credentials: false'),2)
        self.assertIn('tools.check_release_urls',job)
        self.assertIn('run: python3 -B -S -m tools.replay_paths',job)
        self.assertIn('run: python3 -B -m tools.replay_answers',job)
        self.assertNotRegex(job,r'write|github\.token|secrets\.|continue-on-error|always\(')

    def test_require_hash_and_html_for_each_adopted_answer_before_fetch(self):
        for invalid in ('',self.manifest.splitlines()[0],self.manifest*2,
                        self.manifest.replace('sample/','../'),
                        self.manifest.replace('sample/','unknown/'),
                        self.manifest.replace(sha(self.raw),'bad-hash'),
                        self.manifest.replace(self.ident,'short')):
            with self.subTest(invalid=invalid[:25]),patch.object(audit,'download') as get, \
                    self.assertRaises(ValueError):
                audit.replay(self.plans,self.where,invalid)
            get.assert_not_called()
        with patch.object(audit,'download') as get,redirect_stdout(StringIO()) as output:
            audit.replay({'sample':dict(self.plan,targets=[dict(contract='web-address')])},
                         self.where,'f'*64+'  catalog.json')
            get.assert_not_called()
            self.assertIn('No paired',output.getvalue())

    def test_validate_origin_pin_hash_and_binding_before_cloning(self):
        for raw,manifest in [(self.raw+b' ',self.manifest)]+[
            (encode(row),self.hashes(encode(row))) for row in (
                dict(self.record,origin=dict(self.where,attempt=1)),
                dict(self.record,project=dict(self.project,tag='v2')),
                dict(self.record,source=dict(self.target,function='other')),
                dict(self.record,id='d'*64),dict(self.record,plan_sha256='a'*64))]:
            with patch.object(audit,'download',return_value=raw), \
                    patch.object(audit,'clone_tag') as clone,self.assertRaises(ValueError):
                audit.replay(self.plans,self.where,manifest)
            clone.assert_not_called()

    def test_download_is_pinned_bounded_and_retries_stale_bytes(self):
        from io import BytesIO
        with patch.object(audit,'build_opener') as opener,patch.object(audit,'sleep'):
            fetch=opener.return_value.open
            fetch.side_effect=[BytesIO(b'obsolete'),BytesIO(self.raw)]
            path=self.path+'.json'
            self.assertEqual(audit.download(path,sha(self.raw),self.where),self.raw)
            self.assertEqual(fetch.call_count,2)
            fetch.assert_called_with(audit.SITE+path+'?run=189-2-2',timeout=15)
            for bad in ('../other.json','https://example.invalid/'+path,self.path+'.html'):
                with self.assertRaises(ValueError):
                    audit.download(bad,sha(self.raw),self.where)
            self.assertEqual(fetch.call_count,2)
            large=b'x'*(audit.MAX_BYTES+1)
            fetch.side_effect=[BytesIO(large) for _ in range(3)]
            with self.assertRaisesRegex(ValueError,'mismatch'):
                audit.download(path,sha(large),self.where)

    def test_only_exact_tag_fetched_and_moved_tag_rejected(self):
        with TemporaryDirectory() as root,patch.object(audit.git,'_git') as git, \
                patch.object(audit.projects,'local_tag',return_value='0'*40):
            path=Path(root)/'app'
            with self.assertRaisesRegex(ValueError,'tag'):
                audit.clone_tag(path,self.project)
            init,fetch=git.call_args_list
            self.assertIn('--bare',init.args)
            self.assertIn('--no-recurse-submodules',fetch.args)
            self.assertTrue(fetch.kwargs['fetch'])
            self.assertEqual(fetch.args[-2:],('https://github.com/other/sample.git',
                                             'refs/tags/v1:refs/tags/v1'))

    def test_replay_requires_cli_measurement_and_displays_reproduced_failure(self):
        for verdict in ('match','not_run','wrong_attempt','incomplete'):
            result=dict(id=self.ident,status='failed',replay='not_run' if verdict=='not_run' else 'match',
                        project='sample',origin=self.where,
                        publication_check='mismatch' if verdict=='wrong_attempt' else 'match',
                        verification=dict(internal_consistency='match',independent_digest='match',
                                          source_replay='match',expectation='failed',
                                          behavioral_replay='unavailable' if verdict=='incomplete' else 'match'),
                        sha256=sha(self.raw),source='match',independent_digest='match')
            with patch.object(audit,'download',return_value=self.raw) as get, \
                    patch.object(audit,'clone_tag') as clone,redirect_stdout(StringIO()) as out, \
                    patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0,encode(result))) as cli:
                if verdict=='match':
                    audit.replay(self.plans,self.where,self.manifest)
                    self.assertIn(self.ident,out.getvalue())
                    self.assertIn('failed',out.getvalue())
                else:
                    with self.assertRaises(ValueError):
                        audit.replay(self.plans,self.where,self.manifest)
                get.assert_called_once()
                clone.assert_called_once()
                command=cli.call_args.args[0]
                self.assertEqual(command[1:6],['-B','-m','portal','projects','verify-answer'])
                self.assertNotIn(self.record['replay'],command)
                self.assertEqual(command[command.index('--publication')+1],'example/evidence@189.2')
                self.assertEqual(command[command.index('--id')+1],self.ident)
                self.assertEqual(command[command.index('--expected')+1],sha(self.raw))
                self.assertEqual(command[command.index('--git')+1],str(clone.call_args.args[0]))
                self.assertTrue(cli.call_args.kwargs['check'])
                self.assertFalse(Path(command[command.index('--report')+1]).exists())
