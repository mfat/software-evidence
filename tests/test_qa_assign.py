import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from portal import core, qa_inventory as inv, qa_protocol as protocol, qa_readers as readers


class Assignment(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        repo = self.repo = self.root/'clone'
        repo.mkdir()
        (repo/'module.py').write_text('import subprocess\nsubprocess.run(["echo"]); subprocess.run(["echo"])\n'
                                      'open("executed", "w")\n')
        (repo/'README.md').write_text('https://example.org https://example.com\n')
        (repo/'thing.go').write_text('func release() { clean() }\n')
        for cmd in ('init -q','add .','-c user.name=Fixture -c user.email=test@example.org commit -qm init','tag v3'):
            subprocess.run(['git', *cmd.split()], cwd=repo, check=True)
        self.cli('export', 'example/unrelated', '--tag','v3','--behavior')
        self.req = protocol.load(self.root/'request.json')
        self.plan, self.files = inv.assign(self.req, repo)
        self.blind = self.root/'blind'
        self.blind.write_text(inv.digest(self.plan['brief'])+'\nimplementation thing.go:1-1 <script>clean</script>\n')
        self.head = self.plan['assignment_sha256']+' '+core.sha(self.blind.read_bytes())+'\n'
        self.rows = [f'G{i} explained worker launches a helper' for i,_ in enumerate(self.plan['groups'],1)]
        self.rows += [f'Q{i} search sample' for i in range(1,22)]
        self.rows[-5] = 'Q17 cite D1'

    def cli(self, *args, status=0):
        r = subprocess.run([sys.executable,'-m','portal','qa',*args,'--git',self.repo],
                           cwd=self.root, env=dict(os.environ,PYTHONPATH=str(core.BASE)), capture_output=True)
        self.assertEqual(r.returncode,status,r.stderr)

    def reply(self, name, rows):
        path = self.root/name
        path.write_text(self.head+'\n'.join(rows)+'\n')
        return readers.read(self.plan,self.files,name,self.blind,path)

    def test_inventory(self):
        self.cli('assign')
        copy = core.read(self.root/'assignments/assignment.json')
        self.assertEqual(copy,self.plan)
        calls = [g for g in copy['groups'] if g['category']=='process']
        self.assertEqual(len(calls),1)
        self.assertEqual(len(calls[0]['sites']),2)
        self.assertEqual(len({s['id'] for s in calls[0]['sites']}),2)
        self.assertEqual(len([s for g in copy['groups'] if g['topic']=='network' for s in g['sites']]),1)
        self.assertFalse(any(g['topic'] in ('telemetry','shell','secrets-flow') for g in copy['groups']))
        self.assertFalse((self.repo/'executed').exists())
        self.assertEqual(copy['counts']['operations'],copy['analyzer']['sites'])

    def test_reject_incomplete(self):
        for rows in [self.rows[1:],self.rows[:-1],self.rows+self.rows[:1],
                     self.rows+['G1.999 irrelevant unknown'],['G1 duplicate G1 self']+self.rows[1:],
                     self.rows[:-1]+['Q21 cite D99']]:
            with self.assertRaises(ValueError):
                self.reply('A',rows)
        self.blind.write_text(self.blind.read_text().replace('thing.go','../thing.go'))
        with self.assertRaises(ValueError):
            self.reply('A',self.rows)

    def test_replay(self):
        first = self.reply('A',self.rows)
        self.assertEqual(first['discovery']['findings'][0]['overlap'],'outside inventory')
        second = self.reply('B',self.rows+['G1.1 irrelevant lookalike'])
        self.assertEqual(len(readers.reconcile(self.plan,[first,second])['queue']),1)
        (self.repo/'module.py').write_text('edited working tree')
        self.cli('reconcile','--reader','A','blind','A','--reader','B','blind','B')
        page = (self.root/'investigation/index.html').read_text()
        self.assertIn('Relevance disputed',page)
        self.assertNotIn('<script>',page)
        self.assertIn('&lt;script&gt;',page)
        self.blind.write_text(self.blind.read_text()+'\n')
        self.cli('reconcile','--reader','A','blind','A','--out','changed',status=1)
        self.assertFalse((self.root/'changed').exists())

    def test_unresolved_not_dispute(self):
        first = self.reply('A', self.rows)
        second = self.reply('B', ['G1 unresolved ambiguous']+self.rows[1:])
        report = readers.reconcile(self.plan,[first,second])
        self.assertFalse(report['queue'])
        self.assertEqual(report['gaps'][0]['group'],'G1')
