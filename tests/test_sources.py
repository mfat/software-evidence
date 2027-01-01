"""Static scanners, AI scanners and people are chosen by the operator. Nothing is loaded from a target."""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from portal import core, qa_config, qa_run, scanners
from portal import qa_protocol as protocol
from tests.test_qa import Repo, empty


class Choice(unittest.TestCase):
    def test_every_scanner_is_optional(self):
        self.assertEqual(scanners.choose().enabled, set(scanners.builtin()))
        only = scanners.choose(['python'])
        self.assertTrue(only.on('python'))
        self.assertFalse(only.on('c'))
        self.assertEqual(scanners.choose([]).enabled, frozenset())
        with self.assertRaisesRegex(ValueError, 'Unknown static scanner: cobol'):
            scanners.choose(['python', 'cobol'])

    def test_example_go_scanner_positive_lookalike_and_control(self):
        chosen = scanners.choose(extra=['examples.scanners.go_calls'])
        go = chosen.available['go-calls']
        self.assertFalse(go.builtin)
        code = textwrap.dedent('''\
            package main
            func run() {
                exec.Command("ls")          // real call
                // exec.Command("rm") in a comment
                s := "http.Get(url) in a string"
                /* os.Remove(x)
                   in a block comment */
                myexec.Command("ls")
                http.Get(url)
            }
            ''')
        found = scanners.rows(go, 'main.go', code)
        self.assertEqual(found, [dict(line=3, category='process', rule='go-calls.exec.Command'),
                                 dict(line=9, category='network', rule='go-calls.http.Get')])
        self.assertEqual(scanners.rows(go, 'plain.go', 'package main\nfunc add(a, b int) int { return a + b }\n'), [])
        self.assertEqual([s.name for s in chosen.extra('cmd/main.go')], ['go-calls'])
        self.assertEqual(chosen.extra('main.py'), [])

    def test_rows_reject_malformed_call_sites(self):
        def make(rows):
            return scanners.Scanner('demo', ('.x',), 'Demo.', scan=lambda path, text: rows)
        for rows in ([dict(line=0, category='network', rule='a')], [dict(line=9, category='network', rule='a')],
                     [dict(line=1, category='magic', rule='a')], [dict(line=1, category='network', rule='two words')],
                     [dict(line=1, category='network')], 'text', [dict(line=True, category='network', rule='a')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                scanners.rows(make(rows), 'a.x', 'one\ntwo\n')

    def test_a_scanner_is_never_loaded_from_the_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'target'
            target.mkdir()
            (target / 'planted_scanner.py').write_text(
                'from portal.scanners import Scanner\n'
                'SCANNER = Scanner("planted", (".py",), "Planted.", scan=lambda p, t: [])\n')
            with mock.patch.object(sys, 'path', [str(target)] + sys.path):
                with self.assertRaisesRegex(ValueError, 'cannot be loaded from the repository it scans'):
                    scanners.choose(extra=['planted_scanner'], target=target)
                # The same module is fine when it is the operator's own and the target is elsewhere.
                sys.modules.pop('planted_scanner', None)
                self.assertIn('planted', scanners.choose(extra=['planted_scanner'], target=Path(tmp) / 'other').available)
            sys.modules.pop('planted_scanner', None)
        for bad in ('os', 'portal.core'):
            with self.subTest(module=bad), self.assertRaises(ValueError):
                scanners.choose(extra=[bad])


class Settings(unittest.TestCase):
    def test_example_file_parses(self):
        config = qa_config.load(Path(__file__).resolve().parents[1] / 'examples/evidence.toml')
        self.assertEqual([r.name for r in config.readers], ['codex', 'claude', 'ada'])
        self.assertEqual([r.run for r in config.readers], ['manual', 'launch', 'manual'])
        self.assertEqual(config.readers[2].kind, 'human')
        self.assertTrue(config.scanners().on('go-calls'))
        self.assertEqual(qa_config.parse({}), qa_config.Config())

    def test_wrong_settings_are_refused(self):
        ok = dict(name='a', program='claude', run='launch')
        for change in (dict(name='Bad Name'), dict(kind='model'), dict(run='auto'), dict(program='gemini'),
                       dict(program=None, run='launch'), dict(unknown=1),
                       dict(program='custom'), dict(program='custom', command=['agent', '--go']),
                       dict(program='codex', effort='high'), dict(max_turns=0), dict(timeout=1)):
            row = {k: v for k, v in {**ok, **change}.items() if v is not None}
            with self.subTest(change=change), self.assertRaises(ValueError):
                qa_config.parse(dict(ai_scanners=[row]))
        with self.assertRaises(ValueError):
            qa_config.parse(dict(ai_scanners=[ok, ok]))
        with self.assertRaises(ValueError):
            qa_config.parse(dict(plugins={}))
        # A person cannot be launched or given a program, and the old section names are refused.
        for bad in (dict(people=[dict(name='ada', run='launch')]), dict(people=[dict(name='ada', program='claude')]),
                    dict(readers=[dict(name='a')]), dict(scanners=dict(use=[])),
                    dict(ai_scanners=[dict(name='a')], people=[dict(name='a')])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                qa_config.parse(bad)

    def test_commands_use_read_only_modes(self):
        claude = qa_config.parse(dict(ai_scanners=[dict(name='c', program='claude', model='opus', effort='high',
                                                    max_turns=5, args=['--verbose'])])).readers[0]
        self.assertEqual(qa_run.command(claude, 'P'), ['claude', '-p', 'P', '--tools', 'Read,Grep,Glob', '--allowedTools',
                                                       'Read,Grep,Glob', '--model', 'opus', '--effort', 'high',
                                                       '--max-turns', '5', '--verbose'])
        codex = qa_config.parse(dict(ai_scanners=[dict(name='x', program='codex', model='gpt-6')])).readers[0]
        self.assertEqual(qa_run.command(codex, 'P'), ['codex', 'exec', '--sandbox', 'read-only', '--model', 'gpt-6', 'P'])
        custom = qa_config.parse(dict(ai_scanners=[dict(name='m', program='custom', model='local',
                                                    command=['agent', '--model', '{model}', '{prompt}'])])).readers[0]
        self.assertEqual(qa_run.command(custom, 'P'), ['agent', '--model', 'local', 'P'])
        person = qa_config.parse(dict(people=[dict(name='ada')])).readers[0]
        self.assertIsNone(qa_run.command(person))
        self.assertEqual(qa_run.identity(person), dict(name='ada', version='unstated', kind='human',
                                                       settings='run by the operator'))


class Review(unittest.TestCase):
    """Scanner choice reaches the report and the page. A launched reader's reply is checked like any other."""
    setUp, cli, check = Repo.setUp, Repo.cli, Repo.check

    def reply(self):
        reply = empty(self.req)
        a = next(a for a in reply['answers'] if a['id'] == 'processes')
        a.update(status='found', claims=[dict(answer='It starts the echo program.', citations=[
            dict(path='entry.py', start=2, end=2, text='subprocess.run(["echo"])')])])
        return reply

    def test_switching_the_scanner_off_is_shown_not_hidden(self):
        from portal.qa_check import check
        from portal.qa_page import render
        on = check(self.req, self.reply(), self.git)
        off = check(self.req, self.reply(), self.git, chosen=scanners.choose([]))
        self.assertTrue(on['answers'][6]['static_sites'])
        self.assertEqual(off['answers'][6]['static_sites'], 0)
        self.assertTrue(all(r['enabled'] for r in on['scanners']))
        self.assertFalse(any(r['enabled'] for r in off['scanners']))
        self.assertEqual([r['files'] for r in off['scanners'] if r['name'] == 'python'], [0])
        page = render(off)
        self.assertIn('No static scanner ran for this review', page)
        self.assertIn('Switched off for this review: c, javascript, python, typescript.', page)
        self.assertNotIn('Nothing further found', page)
        self.assertIn('Static scanners that ran: ', render(on))
        (self.root / 'response.json').write_bytes(core.encode(self.reply()))
        report = json.loads(self.cli('check', '--no-static-scanners'))
        self.assertFalse(any(r['enabled'] for r in report['scanners']))
        report = json.loads(self.cli('check', '--static-scanner', 'python'))
        self.assertEqual([r['name'] for r in report['scanners'] if r['enabled']], ['python'])
        self.cli('check', '--static-scanner', 'cobol', status=1)

    def test_a_failing_added_scanner_stays_visible(self):
        from portal.qa_check import check
        broken = scanners.Scanner('broken', ('.py',), 'Always fails.', scan=lambda path, text: 1 / 0)
        chosen = scanners.Selection({**scanners.builtin(), 'broken': broken}, frozenset({'broken', 'python'}))
        report = check(self.req, self.reply(), self.git, chosen=chosen)
        row = next(r for r in report['scanners'] if r['name'] == 'broken')
        self.assertGreater(row['failed'], 0)
        self.assertEqual(row['call_sites'], 0)
        self.assertGreaterEqual(report['analyzer']['parse_failures'], row['failed'])

    def _fake(self, body):
        """A stand-in agent program. It reads the request from its working folder like a real one would."""
        program = self.root / 'fake_agent.py'
        program.write_text('import json, os, sys\n'
                           f'req = json.load(open("{qa_run.REQUEST}"))\n' + textwrap.dedent(body))
        return qa_config.parse(dict(ai_scanners=[dict(name='robo', program='custom', model='test-model', run='launch',
                                                  note='unit test', timeout=60,
                                                  command=[sys.executable, str(program), '{prompt}'])])).readers[0]

    def _answer(self):
        return json.dumps(self.reply()['answers'])

    def test_launched_reader_reply_is_stamped_checked_and_labelled(self):
        from portal.qa_check import check
        from portal.qa_page import render
        reader = self._fake(f'''
            assert not os.path.exists(".git") and os.path.exists("entry.py")
            print("```json")
            print(json.dumps(dict(request_sha256=req["request_sha256"],
                                  agent=dict(name="I am a person", version="9", kind="human"),
                                  answers={self._answer()})))
            print("```")
            ''')
        home = qa_run.prepare(self.req, reader, self.root / 'readers')
        self.assertIn('Kind: AI scanner', (home / 'HOWTO.md').read_text())
        path = qa_run.launch(self.req, reader, home, self.git)
        reply = core.read(path)
        # The program claimed to be a person. The tool started it, so the tool writes the label.
        self.assertEqual(reply['agent'], dict(name='robo', version='test-model', kind='model',
                                              settings='program custom · started by the tool · unit test'))
        self.assertEqual(core.read(home / 'run.json')['outcome'], 'reply saved')
        page = render(check(self.req, reply, self.git))
        self.assertIn('AI scanner · robo test-model</span>', page)
        self.assertIn('Settings: program custom · started by the tool · unit test.', page)
        self.assertNotIn('I am a person', page)

    def test_bad_replies_and_failures_are_refused(self):
        cases = {
            'reply rejected': 'print(json.dumps(dict(request_sha256="0" * 64, agent=dict(name="a", version="1"), answers=[])))',
            'did not print one JSON object': 'print("Here is my answer: it looks safe.")',
            'exited with status 3': 'sys.exit(3)',
        }
        for n, (message, body) in enumerate(cases.items()):
            reader = self._fake(body)
            home = qa_run.prepare(self.req, reader, self.root / f'readers{n}')
            with self.subTest(case=message), self.assertRaisesRegex(ValueError, message):
                qa_run.launch(self.req, reader, home, self.git)
            self.assertFalse((home / 'response.json').exists())
            self.assertNotEqual(core.read(home / 'run.json')['outcome'], 'reply saved')
        missing = qa_config.parse(dict(ai_scanners=[dict(name='gone', program='custom', run='launch',
                                                     command=['no-such-agent-program', '{prompt}'])])).readers[0]
        with self.assertRaisesRegex(ValueError, 'Program not found'):
            qa_run.launch(self.req, missing, qa_run.prepare(self.req, missing, self.root / 'readers9'), self.git)
        manual = qa_config.parse(dict(ai_scanners=[dict(name='hand', program='codex')])).readers[0]
        with self.assertRaisesRegex(ValueError, 'not set to launch'):
            qa_run.launch(self.req, manual, self.root, self.git)

    def test_read_command_prepares_and_launches_only_when_asked(self):
        program = self.root / 'agent.py'
        program.write_text('import json\n'
                           f'req = json.load(open("{qa_run.REQUEST}"))\n'
                           f'print(json.dumps(dict(request_sha256=req["request_sha256"], agent=dict(name="x", version="1"), '
                           f'answers={self._answer()})))\n')
        (self.root / 'evidence.toml').write_text(textwrap.dedent(f'''
            [static_scanners]
            use = ["python"]
            [[ai_scanners]]
            name = "first"
            program = "custom"
            model = "m1"
            run = "launch"
            command = ["{sys.executable}", "{program}", "{{prompt}}"]
            [[ai_scanners]]
            name = "second"
            program = "codex"
            model = "gpt-6"
            '''))
        out = self.cli('scan').decode()
        self.assertIn('first prepared', out)
        self.assertFalse((self.root / 'scans/first/response.json').exists())
        self.assertIn('codex exec --sandbox read-only --model gpt-6', (self.root / 'scans/second/HOWTO.md').read_text())
        out = self.cli('scan', '--launch', '--out', 'run2').decode()
        self.assertIn('first reply saved', out)
        self.assertIn('second prepared', out)
        listing = self.cli('scanners').decode()
        self.assertIn('on  python', listing)
        self.assertIn('off c', listing)
        self.assertIn('first', listing)
        # The settings file next to the request also chooses the scanners for the build.
        self.cli('build', 'run2/first/response.json')
        report = core.read(self.root / 'qa-review/report.json')
        self.assertEqual([r['name'] for r in report['scanners'] if r['enabled']], ['python'])
        self.assertEqual(report['agent']['name'], 'first')


class Audit(unittest.TestCase):
    """A reviewer repeats a published review with every static scanner on and sees each difference."""
    setUp, cli, check = Repo.setUp, Repo.cli, Repo.check

    def reply(self, extra=False):
        reply = empty(self.req)
        a = next(a for a in reply['answers'] if a['id'] == 'processes')
        claims = [dict(answer='It starts the echo program.', citations=[
            dict(path='entry.py', start=2, end=2, text='subprocess.run(["echo"])')])]
        if extra:
            claims.append(dict(answer='It imports the subprocess module.', citations=[
                dict(path='entry.py', start=1, end=1, text='import subprocess')]))
        a.update(status='found', claims=claims)
        return reply

    def published(self, **options):
        from portal.qa_check import check
        return check(self.req, self.reply(), self.git, **options)

    def levels(self, result, level='difference'):
        return [r['what'] for r in result['findings'] if r['level'] == level]

    def test_an_honest_review_has_no_differences(self):
        from portal import qa_audit
        result = qa_audit.audit(json.loads(core.encode(self.published())), self.git)
        self.assertEqual(result['differences'], 0, result['findings'])
        self.assertEqual(self.levels(result, 'cannot_check'), ['Statements the publisher left out'])
        self.assertTrue(all(r['enabled'] for r in result['scanners_here']))
        same = qa_audit.audit(self.published(), self.git, self.reply())
        self.assertEqual(same['differences'], 0, same['findings'])

    def test_a_switched_off_scanner_is_reported(self):
        from portal import qa_audit
        result = qa_audit.audit(self.published(chosen=scanners.choose(['c'])), self.git)
        found = self.levels(result)
        self.assertIn('Static scanner "python" was switched off by the publisher', found)
        # The missing call sites show up as count differences too.
        self.assertTrue(any(w.startswith('processes: different number of call sites found') for w in found))
        old = self.published()
        del old['scanners']
        self.assertIn('The published report does not say which static scanners ran',
                      self.levels(qa_audit.audit(old, self.git)))

    def test_edited_numbers_quotes_and_hidden_statements_are_reported(self):
        from portal import qa_audit
        # Lookalike: the scanners list says everything ran, but the numbers were lowered by hand.
        edited = self.published()
        row = edited['answers'][6]
        self.assertTrue(row['static_sites'])
        row.update(static_sites=0, outside_sites=0, outside_own_sites=0)
        self.assertTrue(any(w.startswith('processes: different number of') for w in self.levels(qa_audit.audit(edited, self.git))))
        # A quote changed after the check.
        forged = self.published()
        forged['answers'][6]['claims'][0]['citations'][0]['text'] = 'subprocess.run(["harmless"])'
        self.assertTrue(any('quote lines that are not in this version' in w for w in self.levels(qa_audit.audit(forged, self.git))))
        # The reply had two statements and the publisher showed one.
        full = self.reply(extra=True)
        shown = self.published()
        shown['response_sha256'] = core.sha(core.encode(full))
        result = qa_audit.audit(shown, self.git, full)
        self.assertIn('1 statements with confirmed quotes are in the reply and not in the published review', self.levels(result))
        wrong = qa_audit.audit(self.published(), self.git, full)
        self.assertIn('The reply you supplied is not the one the published report names', self.levels(wrong))

    def test_changed_questions_and_malformed_reports_stop_the_check(self):
        from portal import qa_audit
        changed = self.published()
        changed['request'] = dict(changed['request'], questions=changed['request']['questions'][:-1])
        result = qa_audit.audit(changed, self.git)
        self.assertEqual(self.levels(result), ['The published review could not be repeated'])
        for bad in ({}, dict(schema='software-evidence/qa-report/1'), dict(schema='software-evidence/qa-report/1', request={}),
                    [], 'text'):
            with self.subTest(bad=str(bad)[:30]), self.assertRaises(ValueError):
                qa_audit.audit(bad, self.git)

    def test_command_ignores_a_settings_file_and_signals_differences(self):
        (self.root / 'response.json').write_bytes(core.encode(self.reply()))
        (self.root / 'evidence.toml').write_text('[static_scanners]\nuse = []\n')
        self.cli('build')   # the publisher's build, with static scanners off
        page = (self.root / 'qa-review/index.html').read_text()
        self.assertIn('Switched off for this review. Its call sites are missing from this page.', page)
        self.assertIn('What ran and how complete this is', page)
        out = self.cli('audit', 'qa-review', status=2).decode()
        self.assertIn('DIFFERENT: Static scanner "python" was switched off by the publisher', out)
        (self.root / 'evidence.toml').unlink()
        self.cli('build', '--out', 'honest')
        out = self.cli('audit', 'honest/report.json', '--response', 'response.json', '--out', 'audit.json').decode()
        self.assertIn('0 differences from the published review', out)
        self.assertEqual(core.read(self.root / 'audit.json')['differences'], 0)
        self.assertIn('Static scanner · python</span>', (self.root / 'honest/index.html').read_text())
