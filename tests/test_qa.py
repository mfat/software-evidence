import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from portal import qa_protocol as protocol


def empty(req):
    return dict(request_sha256=req['request_sha256'], agent=dict(name='fixture', version='1'),
                answers=[dict(id=q['id'], status='unsure', claims=[], limits='Unknown', searches=[])
                         for q in req['questions']])


class Format(unittest.TestCase):
    def test_lists(self):
        req = protocol.request('outside/util', 'v1', 'a'*40)
        self.assertEqual(len(req['questions']), 15)
        self.assertEqual(len(protocol.questions(True)), 21)
        reply = empty(req)
        protocol.validate(req, reply)
        reply['answers'][0]['id'] = 'shell'
        with self.assertRaises(ValueError):
            protocol.validate(req, reply)


class Repo(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.git = self.root/'clone'
        self.git.mkdir()
        self.file = self.git/'entry.py'
        self.file.write_bytes(b'import subprocess\nsubprocess.run(["echo"])\n# <tag>\r\n')
        (self.git/'untrusted.py').write_text('open("executed", "w")\n')
        for argv in ('init -q', 'add .', '-c user.email=a@example.org -c user.name=Test commit -qm init',
                     'tag v1'):
            subprocess.run(['git', *argv.split()], cwd=self.git, check=True)
        self.cli('export', 'outside/demo', '--tag', 'v1')
        self.req = protocol.load(self.root/'request.json')

    def cli(self, *args, status=0):
        run = subprocess.run([sys.executable, '-m', 'portal', 'qa', *args, '--git', self.git],
                             cwd=self.root, env=dict(os.environ,
                             PYTHONPATH=str(Path(__file__).resolve().parents[1])), capture_output=True)
        self.assertEqual(run.returncode, status, run.stderr)
        return run.stdout

    def test_export(self):
        self.cli('export', 'outside/demo', '--tag', 'v1', '--out', 'again.json')
        self.assertEqual((self.root/'request.json').read_bytes(), (self.root/'again.json').read_bytes())
        self.cli('export', 'outside/demo', '--tag', 'v2', '--out', 'no.json', status=1)
        self.assertFalse((self.git/'executed').exists())

    def response(self):
        reply = empty(self.req)
        a = next(a for a in reply['answers'] if a['id'] == 'processes')
        ref = dict(path='entry.py', start=2, end=2, text='subprocess.run(["echo"])')
        a.update(status='found', claims=[dict(answer='A wrong interpretation', citations=[ref])])
        return reply, a, ref

    def check(self, reply):
        from portal.qa_check import check
        return check(self.req, reply, self.git)

    def test_quotes_and_meaning(self):
        reply, a, ref = self.response()
        self.file.write_text('replaced')
        report = self.check(reply)
        row = report['answers'][6]
        self.assertEqual(row['claims'][0]['meaning'], 'unreviewed')
        self.assertTrue(row['static_sites'])
        self.assertTrue(row['flags'])  # second match in import
        self.assertFalse((self.git/'executed').exists())
        for change in [dict(text='changed'), dict(start=1, end=1), dict(path='absent'),
                       dict(end=20), dict(text='subprocess.run(["Echo"])')]:
            with self.subTest(change=change):
                a['claims'][0]['citations'] = [ref, dict(ref, **change)]
                r = self.check(reply)
                self.assertEqual(r['counts']['dropped_citations'], 1)
                self.assertFalse(r['answers'][6]['claims'])
        a['claims'][0]['citations'] = []
        self.assertEqual(self.check(reply)['counts']['rejected'], 1)
        a['claims'] = []
        self.assertEqual(self.check(reply)['counts']['rejected'], 1)

    def test_search(self):
        reply, a, ref = self.response()
        s = dict(pattern='(x+)+$', paths=['.'])
        a.update(status='not_found', claims=[], searches=[s])
        self.assertEqual(self.check(reply)['answers'][6]['result'], 'needs_review')
        other = reply['answers'][0]
        other.update(status='not_found', searches=[s])
        self.assertEqual(self.check(reply)['answers'][0]['result'], 'no_search_hits')
        s['paths'] = ['missing']
        self.assertEqual(self.check(reply)['answers'][0]['result'], 'needs_review')
        s.update(pattern='SUBPROCESS', paths=['entry.py'])
        self.assertEqual(self.check(reply)['answers'][0]['searches'][-1]['matching_files'], 1)

    def test_reject(self):
        reply, a, ref = self.response()
        for bad in ['../outside', '/absolute', 'a\\b', 'c:bad', './file', 'a//b']:
            ref['path'] = bad
            with self.assertRaises(ValueError):
                self.check(reply)
        ref['path'] = 'entry.py'
        reply['request_sha256'] = '0'*64
        with self.assertRaises(ValueError):
            self.check(reply)
        self.req['questions'][0]['patterns'] = ['bogus']
        with self.assertRaises(ValueError):
            self.check(empty(self.req))

    def test_build(self):
        from portal import core
        reply, a, ref = self.response()
        a['claims'][0]['answer'] = '<script>fake()</script>'
        ref.update(start=3, end=3, text='# <tag>\r')
        (self.root/'response.json').write_bytes(core.encode(reply))
        self.cli('build')
        page = (self.root/'qa-review/index.html').read_text()
        self.assertNotIn('<script', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertIn('&lt;tag&gt;', page)
        self.assertIn('meaning unreviewed', page)
        self.assertIn('/blob/'+self.req['commit']+'/entry.py#L3-L3', page)
        self.assertEqual(core.decode(self.cli('check')), core.read(self.root/'qa-review/report.json'))
        ref.update(text='mismatch')
        (self.root/'response.json').write_bytes(core.encode(reply))
        self.cli('build', '--out', 'bad', status=2)
        self.assertNotIn('fake()', (self.root/'bad/index.html').read_text())

    def test_review_is_separate(self):
        from portal.qa_check import adjudicate
        from portal.qa_page import render
        reply, _, _ = self.response()
        report = self.check(reply)
        claim = report['answers'][6]['claims'][0]
        decision = dict(id=claim['id'], verdict='incorrect', reason='Quote does not establish this.')
        review = dict(request_sha256=self.req['request_sha256'], response_sha256=report['response_sha256'],
                      reviewer='<outside>', decisions=[decision])
        self.assertEqual(adjudicate(report, review)['judgments'], {'incorrect': 1})
        self.assertIn('incorrect according to &lt;outside&gt;', render(report))
        review['response_sha256'] = 'a'*64
        with self.assertRaises(ValueError):
            adjudicate(report, review)

    def test_custom_questions(self):
        q = dict(id='other', question='Other?', evidence='Call site', patterns=['abc'])
        req = protocol.request('outside/demo', None, self.req['commit'], True,
                               dict(version=1, questions=[q]))
        self.assertEqual(len(req['questions']), 22)
        self.assertEqual(self.check_for(req)['answers'][-1]['id'], 'other')
        q['id'] = 'network'
        with self.assertRaises(ValueError):
            protocol.questions(False, dict(version=1, questions=[q]))

    def check_for(self, req):
        from portal.qa_check import check
        return check(req, empty(req), self.git)

    def test_literal_search_and_skip(self):
        from portal import core
        (self.git/'binary').write_bytes(b'x\x00y')
        (self.git/'linked').symlink_to(self.file)
        for argv in ('add .', '-c user.email=a@example.org -c user.name=Test commit -qm change', 'tag v2'):
            subprocess.run(['git', *argv.split()], cwd=self.git, check=True)
        self.cli('export', 'outside/demo', '--tag', 'v2', '--out', 'v2.json')
        req = protocol.load(self.root/'v2.json')
        reply = empty(req)
        reply['answers'][0].update(status='not_found', searches=[dict(pattern='a.*b', paths=['.'])])
        (self.root/'response.json').write_bytes(core.encode(reply))
        result = core.decode(self.cli('check', '--request', 'v2.json'))
        self.assertEqual(len(result['skipped']), 2)
        self.assertEqual(result['answers'][0]['flags'], ['Files skipped'])
        (self.root/'response.json').write_bytes(core.encode(empty(self.req)))
        self.cli('build', '--latest-tag', 'v2')
        self.assertIn('supplied release differs', (self.root/'qa-review/index.html').read_text())
        subprocess.run(['git', 'tag', '-f', 'v1'], cwd=self.git, capture_output=True, check=True)
        self.cli('check', status=1)

    def test_cannot_supply_judgments(self):
        reply, a, ref = self.response()
        a['claims'][0]['meaning'] = 'supported'
        with self.assertRaises(ValueError):
            self.check(reply)
        del a['claims'][0]['meaning']
        ref.update(start=True)
        with self.assertRaises(ValueError):
            self.check(reply)
        (self.root/'response.json').write_text('{"answers":[],"answers":[]}')
        self.cli('check', status=1)

    def test_agreement_is_not_accuracy(self):
        from tools.qa_compare import compare
        a = self.check(self.response()[0])
        b = self.check(empty(self.req))
        result = compare(a, b)
        self.assertEqual(result['same_status'], 14)
        self.assertEqual(result['both_unsure'], 14)
        self.assertEqual(result['both_found'], 0)
        self.assertEqual(compare(a, a)['same_span_questions'], 1)
        b['request'] = {}
        with self.assertRaises(ValueError):
            compare(a, b)
