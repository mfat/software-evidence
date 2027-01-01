"""The hosted one-command review: static scanners only, a hosted model, and the owner's own agent."""
import io
import json
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path

from portal import core, qa_api, qa_auto, qa_check, qa_config, qa_page
from portal import qa_protocol as protocol

CODE = ('import subprocess\n'
        'import urllib.request\n'
        '\n'
        '\n'
        'def fetch(name):\n'
        '    return urllib.request.urlopen("https://example.invalid/" + name).read()\n'
        '\n'
        '\n'
        'def run():\n'
        '    subprocess.run(["echo", "hi"])\n')


def git(folder, *argv):
    subprocess.run(['git', '-c', 'user.email=a@example.org', '-c', 'user.name=Test', *argv], cwd=folder, check=True,
                   capture_output=True)


class Project(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.git = self.root / 'project'
        self.git.mkdir()
        (self.git / 'app.py').write_text(CODE)
        (self.git / 'README.md').write_text('A demo.\n')
        git(self.git, 'init', '-q', '-b', 'main')
        git(self.git, 'add', '.')
        git(self.git, 'commit', '-qm', 'init')
        self.head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=self.git, check=True,
                                   capture_output=True, text=True).stdout.strip()

    def config(self, text=''):
        import tomllib
        return qa_config.parse(tomllib.loads(text))

    def commit(self, message='more'):
        git(self.git, 'add', '-A')
        git(self.git, 'commit', '-qm', message)


class StaticOnly(Project):
    def test_a_review_without_ai_says_so_and_states_nothing(self):
        status, text = qa_auto.auto('outside/demo', self.git, self.config(), self.root / 'site')
        self.assertEqual(status['commit'], self.head)
        self.assertEqual(status['ai_scanners'], [])
        self.assertIn('AI scanners used: none', text)
        page = (self.root / 'site' / 'index.html').read_text()
        self.assertIn('Static scanners only · no AI scanner ran', page)
        self.assertIn('No AI scanner ran for this review', page)
        # Nothing may be labelled as written by an AI scanner or a person, and no question is called "unsure".
        self.assertNotIn('AI scanner · none', page)
        self.assertNotIn('Person ·', page)
        self.assertNotIn('The AI scanner was unsure', page)
        self.assertNotIn('Scanner unsure', page)
        report = core.read(self.root / 'site' / 'report.json')
        self.assertEqual(report['agent']['kind'], 'none')
        self.assertEqual(report['counts']['claims'], 0)
        brief = core.read(self.root / 'site' / 'brief.json')
        self.assertEqual(brief['sources']['statements'], 'none_static_scanners_only')
        self.assertEqual({'index.html', 'report.json', 'brief.json', 'request.json', 'response.json', 'status.json',
                          '.nojekyll'}, {p.name for p in (self.root / 'site').iterdir()})

    def test_kind_none_cannot_carry_a_statement_or_a_finding_of_absence(self):
        req = protocol.request('outside/demo', None, self.head)
        reply = qa_auto.blank(req)
        protocol.validate(req, reply)
        reply['answers'][0].update(status='not_found', searches=[dict(pattern='x', paths=['.'])])
        with self.assertRaisesRegex(ValueError, 'has no statements'):
            protocol.validate(req, reply)

    def test_a_switched_off_static_scanner_stays_visible(self):
        status, _ = qa_auto.auto('outside/demo', self.git, self.config('[static_scanners]\nuse = ["c"]\n'), self.root / 'site')
        off = [s['name'] for s in status['static_scanners'] if not s['enabled']]
        self.assertIn('python', off)
        self.assertIn('Switched off for this review', (self.root / 'site' / 'index.html').read_text())


class Reply:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self, n=-1):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *rest):
        return False


def chat(text):
    return Reply(dict(choices=[dict(message=dict(content=text))]))


API = '[[ai_scanners]]\nname = "free"\nprogram = "api"\nprovider = "groq"\nmodel = "openai/demo"\nrun = "launch"\n'


class HostedModel(Project):
    def reader(self, text=API):
        return self.config(text).readers[0]

    def scan(self, respond, text=API, environ=None):
        req = protocol.request('outside/demo', None, self.head)
        seen, waits = [], []

        def opener(request, timeout):
            seen.append(request)
            return respond(json.loads(request.data), len(seen))
        reply, record = qa_api.scan(req, self.reader(text), self.git, opener=opener, sleep=waits.append,
                                    environ=dict(GROQ_API_KEY='secret-token') if environ is None else environ)
        return req, reply, record, seen, waits

    def test_statements_cite_only_lines_that_were_shown_and_the_tool_copies_the_quote(self):
        def respond(body, n):
            user = body['messages'][1]['content']
            if 'Does it start other programs' in user or 'subprocess' in user and 'Question: ' in user and 'programs' in user:
                return chat(json.dumps(dict(status='found', limits='Only these lines.', claims=[
                    dict(answer='It runs the echo program.', lines=[dict(path='app.py', start=10, end=10)]),
                    dict(answer='Invented.', lines=[dict(path='app.py', start=900, end=901)]),
                    dict(answer='Also invented.', lines=[dict(path='secret.py', start=1, end=1)])])))
            return chat('```json\n{"status":"unsure","limits":"Cannot tell.","claims":[]}\n```')
        req, reply, record, seen, waits = self.scan(respond)
        protocol.validate(req, reply)
        self.assertEqual(reply['agent']['kind'], 'model')
        self.assertIn('the tool chose the excerpts', reply['agent']['settings'])
        found = [a for a in reply['answers'] if a['status'] == 'found']
        self.assertEqual([a['id'] for a in found], ['processes'])
        claim, = found[0]['claims']
        self.assertEqual(claim['citations'], [dict(path='app.py', start=10, end=10, text='    subprocess.run(["echo", "hi"])')])
        self.assertIn('2 statement(s) were dropped', found[0]['limits'])
        self.assertIn('did not read the rest of the code', found[0]['limits'])
        # The full check accepts the quote, and the key never appears in what is kept.
        report = qa_check.check(req, reply, self.git)
        self.assertEqual(report['counts']['claims'], 1)
        self.assertEqual(report['counts']['rejected_claims'], 0)
        self.assertNotIn('secret-token', json.dumps([reply, record]))
        self.assertEqual(seen[0].get_header('Authorization'), 'Bearer secret-token')
        self.assertEqual(seen[0].full_url, 'https://api.groq.com/openai/v1/chat/completions')
        self.assertTrue(all(w == qa_api.PAUSE for w in waits))
        # A question with no candidate line is not sent at all.
        silent = [row for row in record['questions'] if not row['asked']]
        self.assertTrue(silent)
        self.assertEqual(record['requests'], len(seen))

    def test_text_inside_the_code_cannot_add_fields_or_statuses(self):
        req, reply, *_ = self.scan(lambda body, n: chat('{"status":"safe","limits":"x","claims":[]}'))
        self.assertTrue(all(a['status'] == 'unsure' and not a['claims'] for a in reply['answers']))
        self.assertTrue(any('unknown status' in a['limits'] for a in reply['answers']))

    def test_too_many_requests_waits_and_then_gives_up_visibly(self):
        def limited(body, n):
            raise urllib.error.HTTPError('https://x.invalid', 429, 'Too many', {'Retry-After': '7'}, io.BytesIO(b'no'))
        req, reply, record, seen, waits = self.scan(limited)
        self.assertIn(7, waits)
        self.assertTrue(all(a['status'] == 'unsure' for a in reply['answers']))
        self.assertTrue(any('request limit' in a['limits'] for a in reply['answers']))

        def long_wait(body, n):
            raise urllib.error.HTTPError('https://x.invalid', 429, 'Too many', {'Retry-After': '86400'}, io.BytesIO(b''))
        *_, waits = self.scan(long_wait)
        self.assertNotIn(86400, waits)

    def test_a_missing_key_and_bad_settings_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'GROQ_API_KEY'):
            self.scan(lambda body, n: chat('{}'), environ={})
        for bad in ('[[ai_scanners]]\nname="a"\nprogram="api"\nmodel="m"\n',
                    '[[ai_scanners]]\nname="a"\nprogram="api"\nprovider="groq"\n',
                    '[[ai_scanners]]\nname="a"\nprogram="api"\nprovider="nowhere"\nmodel="m"\n',
                    # GitHub Models was retired in July 2026 and is no longer a known service.
                    '[[ai_scanners]]\nname="a"\nprogram="api"\nprovider="github"\nmodel="m"\n',
                    '[[ai_scanners]]\nname="a"\nprogram="api"\nbase_url="http://plain.invalid/v1"\nkey_env="K"\nmodel="m"\n',
                    '[[ai_scanners]]\nname="a"\nprogram="api"\nbase_url="https://ok.invalid/v1"\nmodel="m"\n',
                    '[[ai_scanners]]\nname="a"\nprogram="claude"\nprovider="groq"\n'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.config(bad)
        own = self.reader('[[ai_scanners]]\nname="a"\nprogram="api"\nbase_url="https://ok.invalid/v1/chat/completions"\n'
                          'key_env="MY_KEY"\nmodel="m"\n')
        self.assertEqual(qa_api.service(own), dict(url='https://ok.invalid/v1/chat/completions', key='MY_KEY', wire='openai'))

    def test_an_answer_without_model_text_says_what_came_back_by_field_name_only(self):
        for body, want in ((dict(error=dict(code='unknown_model', message='No such model')), 'reported an error: unknown_model No such model'),
                           (dict(choices=[dict(finish_reason='length', message=dict(content=None, role='assistant'))]),
                            'finish reason length'),
                           (dict(output=[dict(secret='value')]), 'fields: output'),
                           (dict(choices=[dict(message=dict(refusal='no', content=None))]), 'declined')):
            with self.subTest(want=want):
                req, reply, *_ = self.scan(lambda b, n, body=body: Reply(body))
                limits = ' '.join(a['limits'] for a in reply['answers'])
                self.assertIn(want, limits)
                self.assertNotIn('value', limits)
        parts = dict(choices=[dict(message=dict(content=[dict(type='text', text='{"status":"unsure","limits":"y","claims":[]}')]))])
        req, reply, record, *_ = self.scan(lambda b, n: Reply(parts))
        self.assertTrue(any(row.get('outcome') == 'used' for row in record['questions']))

    def test_anthropic_format(self):
        text = API.replace('groq', 'anthropic')

        def respond(body, n):
            self.assertIn('system', body)
            return Reply(dict(content=[dict(type='text', text='{"status":"unsure","limits":"x","claims":[]}')]))
        req, reply, record, seen, _ = self.scan(respond, text, environ=dict(ANTHROPIC_API_KEY='k'))
        self.assertEqual(seen[0].get_header('X-api-key'), 'k')
        protocol.validate(req, reply)

    def test_a_scanner_that_answers_nothing_is_listed_as_not_used(self):
        from unittest import mock
        with mock.patch.dict('os.environ', {}, clear=False) as env:
            env.pop('GROQ_API_KEY', None)
            status, text = qa_auto.auto('outside/demo', self.git, self.config(API), self.root / 'site')
        self.assertEqual(status['ai_scanners'], [])
        self.assertEqual([row['name'] for row in status['not_used']], ['free'])
        page = (self.root / 'site' / 'index.html').read_text()
        self.assertIn('AI scanner · free', page)
        self.assertIn('Not used', page)
        self.assertIn('**Not used: free.**', text)


OWN = '[[ai_scanners]]\nname = "my-agent"\nrun = "manual"\n'


class OwnAgent(Project):
    def answer(self, request):
        req = protocol.load(request)
        reply = dict(request_sha256=req['request_sha256'], agent=dict(name='anything', version='model-x', kind='human'),
                     answers=[dict(id=q['id'], status='unsure', claims=[], limits='Not read.', searches=[])
                              for q in req['questions']])
        a = next(a for a in reply['answers'] if a['id'] == 'processes')
        a.update(status='found', claims=[dict(answer='It runs echo.', citations=[
            dict(path='app.py', start=10, end=10, text='    subprocess.run(["echo", "hi"])')])])
        path = self.root / 'reply.json'
        path.write_bytes(core.encode(reply))
        return path

    def saved(self):
        req, request = qa_auto.start('outside/demo', self.git, self.root / 'work')
        self.assertEqual(req['commit'], self.head)
        report, target = qa_auto.save('outside/demo', self.git, self.answer(request), 'my-agent', request)
        self.assertEqual(report['counts']['claims'], 1)
        self.assertEqual(target, self.git.resolve() / '.github' / 'software-evidence' / 'reply-my-agent.json')
        self.commit('reply')

    def test_a_saved_reply_is_used_and_always_labelled_as_an_ai_scanner(self):
        self.saved()
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(OWN), self.root / 'site')
        # The review names the commit the agent read. The code is the same at the newest commit.
        self.assertEqual(status['commit'], self.head)
        self.assertNotEqual(status['newest_commit'], self.head)
        self.assertEqual(status['ai_scanners'], ['my-agent'])
        report = core.read(self.root / 'site' / 'report.json')
        self.assertEqual(report['agent']['kind'], 'model')
        self.assertEqual(report['agent']['name'], 'my-agent')
        self.assertEqual(report['agent']['version'], 'model-x')
        self.assertIn('model name self-reported', report['agent']['settings'])
        self.assertEqual(report['counts']['claims'], 1)
        self.assertIn('AI scanner · my-agent model-x', (self.root / 'site' / 'index.html').read_text())

    def test_a_reply_for_older_code_is_not_used_and_the_page_says_why(self):
        self.saved()
        (self.git / 'app.py').write_text(CODE + '\n\ndef more():\n    pass\n')
        self.commit('change')
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(OWN), self.root / 'site')
        self.assertEqual(status['ai_scanners'], [])
        self.assertEqual(status['commit'], status['newest_commit'])
        self.assertIn('older version of the code', status['not_used'][0]['reason'])
        page = (self.root / 'site' / 'index.html').read_text()
        self.assertIn('older version of the code', page)
        self.assertIn('Static scanners only · no AI scanner ran', page)

    def test_no_reply_yet_another_repository_and_a_broken_file(self):
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(OWN), self.root / 'site')
        self.assertIn('No reply has been saved', status['not_used'][0]['reason'])
        self.saved()
        status, _ = qa_auto.auto('other/name', self.git, self.config(OWN), self.root / 'site2')
        self.assertIn('not in the expected form', status['not_used'][0]['reason'])
        (self.git / '.github' / 'software-evidence' / 'reply-my-agent.json').write_text('{"schema": 1}')
        self.commit('broken')
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(OWN), self.root / 'site3')
        self.assertIn('not in the expected form', status['not_used'][0]['reason'])

    def test_a_wrong_quote_is_reported_when_saving_and_left_out_when_published(self):
        req, request = qa_auto.start('outside/demo', self.git, self.root / 'work')
        path = self.answer(request)
        reply = core.read(path)
        next(a for a in reply['answers'] if a['id'] == 'processes')['claims'][0]['citations'][0]['text'] = 'os.system("rm")'
        path.write_bytes(core.encode(reply))
        report, _ = qa_auto.save('outside/demo', self.git, path, 'my-agent', request)
        self.assertEqual(report['counts']['rejected_claims'], 1)
        self.commit('reply')
        status, _ = qa_auto.auto('outside/demo', self.git, self.config(OWN), self.root / 'site')
        self.assertEqual(status['counts']['claims'], 0)
        self.assertEqual(status['counts']['rejected_claims'], 1)

    def test_start_refuses_uncommitted_changes(self):
        (self.git / 'app.py').write_text(CODE + '# edit\n')
        with self.assertRaisesRegex(ValueError, 'Commit your changes first'):
            qa_auto.start('outside/demo', self.git, self.root / 'work')

    def test_the_request_lands_inside_dot_git_by_default(self):
        import os
        import sys
        run = subprocess.run([sys.executable, '-m', 'portal', 'qa', 'agent-start', 'outside/demo', '--git', self.git],
                             env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1])),
                             capture_output=True, text=True, cwd=self.root)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue((self.git / '.git' / 'software-evidence' / 'request.json').is_file())
        self.assertEqual(subprocess.run(['git', 'status', '--porcelain'], cwd=self.git, capture_output=True,
                                        text=True).stdout, '')


class Both(OwnAgent):
    def test_two_ai_scanners_are_shown_side_by_side(self):
        from unittest import mock
        self.saved()

        def opener(request, timeout):
            return chat('{"status":"unsure","limits":"x","claims":[]}')
        with mock.patch.dict('os.environ', dict(GROQ_API_KEY='k')), \
                mock.patch.object(qa_api.urllib.request, 'urlopen', opener), mock.patch.object(qa_api.time, 'sleep', lambda s: None):
            status, _ = qa_auto.auto('outside/demo', self.git, self.config(OWN + API), self.root / 'site')
        self.assertEqual(status['ai_scanners'], ['my-agent', 'free'])
        page = (self.root / 'site' / 'index.html').read_text()
        self.assertIn('AI scanner · my-agent model-x', page)
        self.assertIn('AI scanner · free openai/demo', page)
        self.assertTrue((self.root / 'site' / 'response-free.json').is_file())


if __name__ == '__main__':
    unittest.main()
