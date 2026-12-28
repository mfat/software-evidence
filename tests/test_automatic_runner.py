"""Exercise job separation, public revalidation and deterministic archive integration."""
from contextlib import nullcontext, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import agent, agent_gate, agent_queue, automatic, automatic_runner as runner, automatic_site as site
from portal.core import decode, encode, load, sha
from tests.test_agent import ENV, fixture


def example(source_fixture=None):
    from tests.test_automatic import AutomaticReceipts
    fixture_case = AutomaticReceipts()
    fixture_case.setUp()
    if source_fixture:
        fixture_case.row,fixture_case.files = source_fixture
    return fixture_case.pair()


class AutomaticRunner(TestCase):
    def setUp(self):
        self.row,self.files = fixture()
        release = dict(commit=self.row['commit'],records=[self.row],queue=[self.row['id']])
        empty = dict(release=dict(commit='e'*40,records=[],queue=[]))
        self.evidence = dict(projects=dict(sshpilot=dict(release=release),flickterm=empty))
        self.run = agent.origin(ENV)
        self.roots = dict(sshpilot=Path('test'))
        self.data = load()[0]
        self.pair = example()
        self.item = automatic.issue(*self.pair)

    def test_bad_incomplete_and_replayed_pair(self):
        passed = dict(AUTHOR_RESULT='success',REVIEW_RESULT='success',
                      AUTHOR_SSHPILOT=self.item['author_sha256'],REVIEW_SSHPILOT=self.item['review_sha256'])
        for env, result, expected in ((passed,self.pair,'structure'),(passed,None,'mismatch'),
                (dict(passed,REVIEW_RESULT='failure',REVIEW_SSHPILOT=''),None,'incomplete'),
                (dict(passed,AUTHOR_RESULT='failure',AUTHOR_SSHPILOT=''),None,'incomplete'),
                (dict(passed,REVIEW_RESULT='skipped'),None,'incomplete')):
            with patch.object(agent_gate,'load_pair',return_value=result,
                              side_effect=None if result else ValueError), \
                    patch.object(agent_queue,'source_files',return_value=self.files):
                batch = runner.prepare(env,self.run,self.evidence,self.roots)
                runner.require_batch(batch,self.run)
                self.assertEqual(batch[0]['decision'],expected)
                if expected!='structure':
                    self.assertEqual(batch[0]['checks'],[])
                    self.assertEqual(batch[0]['advisory'],'unavailable')

    def test_partial_runs_replay_each_app_and_flag_only_incomplete_pairs(self):
        from tests.test_automatic import source
        other = source('flickterm', 'void show (void) {\n'
                       ' gtk_uri_launcher_launch (launcher, window, NULL, NULL, NULL);\n}\n')
        row,files = other
        self.evidence['projects']['flickterm']['release'] = dict(
            commit=row['commit'],records=[row],queue=[row['id']])
        roots = dict(self.roots,flickterm=Path('other'))
        sources = dict(sshpilot=self.files,flickterm=files)
        pairs = dict(sshpilot=self.pair,flickterm=example(other))
        # Leave both files on disk. A file with no matching job output
        # must never be admitted even if its contents would replay.
        with TemporaryDirectory() as tmp, patch.object(agent_gate,'BASE',Path(tmp)), \
                patch.object(agent_queue,'source_files',side_effect=lambda repo,commit,key:sources[key]), \
                patch.object(runner,'repositories',return_value=nullcontext(roots)), \
                patch.object(agent_queue,'live_queue',return_value=self.evidence):
            output = Path(tmp)/'result'
            base = dict(ENV,GITHUB_JOB='gate',GITHUB_OUTPUT=str(output),
                        AUTHOR_RESULT='success',REVIEW_RESULT='success')
            for role,index in [('author',1),('review',2)]:
                folder = Path(tmp)/(role+'-artifact')
                folder.mkdir()
                for key,pair in pairs.items():
                    raw = encode(pair[index])
                    (folder/(key+'.json')).write_bytes(raw)
                    base[(role+'_'+key).upper()] = sha(raw)
            for missing,role,digest,reason in [
                    ('flickterm','REVIEW','','incomplete'),
                    ('sshpilot','AUTHOR','','incomplete'),
                    ('flickterm','AUTHOR','d'*64,'mismatch'),
                    ('sshpilot','REVIEW','d'*64,'mismatch')]:
                with self.subTest(missing=missing,role=role,digest=digest):
                    env = {**base,role+'_RESULT':'failure',role+'_'+missing.upper():digest}
                    output.write_bytes(b'')
                    with redirect_stdout(StringIO()):
                        runner.gate(env)
                    emitted = dict(line.split('=',1) for line in output.read_text().splitlines())
                    batch = decode(emitted['batch'].encode())
                    self.assertEqual(sha(encode(batch)),emitted['digest'])
                    self.assertEqual(emitted['blocked'],'true')
                    runner.require_batch(batch,self.run)
                    by_key = {it['project']:it for it in batch}
                    self.assertEqual(by_key[missing]['decision'],reason)
                    self.assertFalse(by_key[missing]['checks'])
                    peer, = set(pairs)-{missing}
                    self.assertEqual(by_key[peer],automatic.issue(*pairs[peer]))
                    self.assertEqual(automatic.status(by_key[peer]),'source_only')

    def test_cancelled_or_unknown_job_cannot_supply_artifacts(self):
        for key in ('AUTHOR_RESULT','REVIEW_RESULT'):
            for result in ('cancelled','unknown',''):
                env = dict(AUTHOR_RESULT='success',REVIEW_RESULT='success',
                           AUTHOR_SSHPILOT=self.item['author_sha256'],REVIEW_SSHPILOT=self.item['review_sha256'])
                env[key] = result
                with patch.object(agent_gate,'load_pair') as replay, self.assertRaises(ValueError):
                    runner.prepare(env,self.run,self.evidence,self.roots)
                replay.assert_not_called()

    def test_no_authority_across_roles_or_runs(self):
        for key in ('GITHUB_JOB','GITHUB_REPOSITORY','GITHUB_REF','GITHUB_EVENT_NAME'):
            with self.assertRaises(ValueError):
                runner.origin({**ENV,'GITHUB_JOB':'archive',key:'other'},'archive')
        with self.assertRaises(ValueError):
            runner.require_batch([self.item],dict(self.run,attempt=2))
        with self.assertRaises(ValueError):
            runner.require_batch([self.item,self.item],self.run)
        with self.assertRaises(ValueError):
            runner.archive(dict(ENV,GITHUB_JOB='archive',RECEIPTS='[]',BATCH_DIGEST='a'*64))

    def test_verified_published_files_only(self):
        files = {'architecture/evidence.json':encode(self.evidence)}
        catalog = site.add(files,self.data,('d'*40,[self.item]))
        self.assertEqual(catalog['count'],1)
        self.assertEqual(catalog['sha256'],sha(files[catalog['path']]))
        self.assertEqual(site.restore(files),('d'*40,[self.item]))
        self.assertEqual(decode(files[catalog['path']])['entries'][0]['status'],'source_only')
        with self.assertRaises(ValueError):
            site.add(files,self.data,('d'*40,[self.item,self.item]))
        with patch.object(runner,'source_files',return_value=self.files),redirect_stdout(StringIO()):
            runner.replay_all([self.item],self.roots,self.data)
            bad = decode(encode(self.item))
            bad['checks'][0]['label']='An unverifiable assertion.'
            with self.assertRaises(ValueError):
                runner.replay_all([bad],self.roots,self.data)
            with self.assertRaises(ValueError):
                runner.replay_all([self.item],self.roots,{'projects':{'sshpilot':{'commit':'0'*40}}})

    def test_offline_receipt_replay(self):
        with TemporaryDirectory() as folder, patch.object(agent_queue,'source_files',return_value=self.files):
            path = Path(folder)/'receipt.json'
            path.write_bytes(encode(self.item))
            digest = sha(path.read_bytes())
            with redirect_stdout(StringIO()):
                self.assertEqual(runner.replay_file(path,Path(folder),digest),0)
            with self.assertRaises(ValueError):
                runner.replay_file(path,Path(folder),'0'*64)
