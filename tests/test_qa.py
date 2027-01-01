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
        self.assertIn('Not checked by a reviewer yet', page)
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
        self.assertIn('A newer version exists: v2. This page describes v1.', (self.root/'qa-review/index.html').read_text())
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

    def test_page_counts_extra_matches_on_accepted_answers(self):
        from portal.qa_page import render
        reply, a, ref = self.response()
        a['claims'].append(dict(answer='Another interpretation', citations=[ref.copy()]))
        b = reply['answers'][0]
        b.update(status='found', claims=[dict(answer='Linked evidence', citations=[ref.copy()])])
        report = self.check(reply)
        self.assertEqual(report['counts']['needs_review'], 0)
        page = render(report)
        self.assertIn('That covers 2 questions with more to check.', page)
        self.assertIn('href="#q-7">07 · Processes', page)
        self.assertIn('do not quote: 1 search and 1 call site in the code.', page)
        self.assertIn('3 citations · 2 repeated uses', page)
        self.assertEqual(page.count('<div class="source"'), 1)
        self.assertEqual(page.count('class="reuse" href="#src-1"'), 2)
        self.assertIn('href="#claim-7-2"', page)
        self.assertIn('href="#claim-1-1"', page)
        self.assertIn('href="#checks-7"', page)

    def test_distinct_ranges_and_paths(self):
        from portal.qa_page import render
        from portal.qa_check import check
        # Even identical blobs at different paths have distinct provenance.
        (self.git/'copy.py').write_bytes(self.file.read_bytes())
        for argv in ('add .', '-c user.email=a@example.org -c user.name=Test commit -qm copy', 'tag v2'):
            subprocess.run(['git', *argv.split()], cwd=self.git, check=True)
        self.cli('export', 'outside/demo', '--tag', 'v2', '--out', 'v2.json')
        req = protocol.load(self.root/'v2.json')
        reply, a, ref = self.response()
        reply['request_sha256'] = req['request_sha256']
        a['claims'][0]['citations'].extend([dict(ref, path='copy.py'),
            dict(ref, start=1, text='import subprocess\n'+ref['text'])])
        page = render(check(req, reply, self.git))
        self.assertEqual(page.count('<div class="source"'), 3)
        self.assertIn('3 citations · 0 repeated uses', page)
        self.assertIn('copy.py#L2-L2', page)

    def test_branch_links_and_unchanged_json(self):
        from portal import core
        source = ('def export(output, display):\n'
                  '    if output:\n        return save()\n'
                  '    elif display:\n        show()\n'
                  '    if private_condition:\n        report()\n'
                  '    finish()\n')
        self.file.write_text(source)
        for argv in ('add .', '-c user.email=a@example.org -c user.name=Test commit -qm branches', 'tag v2'):
            subprocess.run(['git', *argv.split()], cwd=self.git, check=True)
        self.cli('export', 'outside/demo', '--tag', 'v2', '--out', 'v2.json')
        req = protocol.load(self.root/'v2.json')
        reply = empty(req)
        lines = source.splitlines()
        citations = [dict(path='entry.py', start=lo, end=hi, text='\n'.join(lines[lo-1:hi]))
                     for lo, hi in [(2, 5), (7, 7)]]
        reply['answers'][0].update(status='found', claims=[dict(answer='An interpretation', citations=citations)])
        (self.root/'response.json').write_bytes(core.encode(reply))
        self.file.write_text('raise AssertionError("working tree")')
        self.cli('build', '--request', 'v2.json')
        page = (self.root/'qa-review/index.html').read_text()
        self.assertIn('elif display:', page)
        self.assertIn('then stops (return) at <a href="#src-1" title="entry.py">line 3</a>', page)
        self.assertIn('then carries on at', page)
        self.assertIn('entry.py#L6', page)
        self.assertNotIn('private_condition', page)
        self.assertNotIn('working tree', page)
        self.assertEqual(self.cli('check', '--request', 'v2.json'),
                         (self.root/'qa-review/report.json').read_bytes())


class Conditions(unittest.TestCase):
    def scan(self, text, path='file.py'):
        from portal.qa_context import landmarks
        files = {path: ('oid', text, text.casefold())}
        ref = dict(path=path, start=1, end=len(text.splitlines()))
        result = landmarks(files, [dict(claims=[dict(citations=[ref])])])
        return {n: branches for (_, n), branches in result.items()}

    def test_unavailable_or_misleading(self):
        self.assertFalse(self.scan('if x:\n  do()\n', 'sample.txt'))
        self.assertFalse(self.scan('# if ignored:\ntext = "if fake: return secret"'))
        self.assertFalse(self.scan('if x:\n'))
        self.assertFalse(self.scan('if skip:\n    return\n'+'#'*250000))
        self.assertFalse(self.scan('if x:\r    do()\n'))

    def test_else_and_nested_conditions(self):
        rows = self.scan('if enabled:\n if flag:\n  save()\n else:\n  raise ValueError\nfinish()')
        self.assertEqual([b.header for b in rows[3]], [1, 2])
        self.assertEqual(rows[5][1].arm, 'else')
        self.assertEqual(rows[5][1].exit, (5, 'Raise'))
        self.assertIsNone(rows[5][1].after)
        self.assertEqual(rows[3][0].after, 6)
        self.assertNotIn(6, rows)

    def test_other_adapters(self):
        import importlib.util
        for suffix, package in [('js', 'javascript'), ('ts', 'typescript'), ('c', 'c')]:
            with self.subTest(suffix=suffix):
                if not importlib.util.find_spec('tree_sitter_'+package):
                    continue
                start = 'int f(int x)' if suffix == 'c' else 'function f(x)'
                path = 'entry.'+suffix
                rows = self.scan(start+' {\nif (x) {\nreturn 1;\n} else {\nsave();\n}\nnext();\n}', path)
                self.assertEqual(rows[3][0].exit, (3, 'Return'))
                self.assertEqual(rows[5][0].arm, 'else')
                self.assertEqual(rows[5][0].after, 7)
                self.assertNotIn(7, rows)
                self.assertFalse(self.scan(start+' { if (x) a(); else b(); }', path))


class Product(unittest.TestCase):
    """One page a person can read, two readers side by side, separate sign-off and releases."""
    setUp, cli, check = Repo.setUp, Repo.cli, Repo.check

    def found(self, req=None, answer='It starts the echo program.'):
        reply = empty(req or self.req)
        a = next(a for a in reply['answers'] if a['id'] == 'processes')
        ref = dict(path='entry.py', start=2, end=2, text='subprocess.run(["echo"])')
        a.update(status='found', claims=[dict(answer=answer, citations=[ref])])
        return reply, a, ref

    def test_glance_lists_statements_and_gaps(self):
        from portal.qa_page import render
        reply, a, _ = self.found()
        reply['answers'][2].update(status='not_found', searches=[dict(pattern='zzz-absent', paths=['.'])])
        reply['answers'][0].update(status='not_found', searches=[dict(pattern='subprocess', paths=['.'])])
        page = render(self.check(reply))
        glance = page[page.index('id="glance"'):page.index('id="questions"')]
        self.assertIn('It starts the echo program. <a href="#claim-7-1">7.1</a>', glance)
        self.assertIn('AI scanner · fixture 1</span> read this version of the code', glance)
        self.assertIn('No reviewer has checked yet whether the statements are right.', glance)
        self.assertIn('Searched, nothing found', glance)
        self.assertIn('Telemetry</a>', glance)
        # A reader that found nothing while the tool did is called out, never listed as clean.
        self.assertIn('Network</a> <b>but the tool found related code</b>', glance)
        self.assertNotIn('Telemetry</a> <b>', glance)
        self.assertIn('Not determined', glance)
        self.assertIn('Shell</a> · scanner unsure', glance)

    def test_branch_ending_is_stated_in_words(self):
        from portal import core
        source = 'def f(a, b):\n    if a:\n        return save()\n    elif b:\n        show()\n    deploy()\n'
        self.file.write_text(source)
        for argv in ('add .', '-c user.email=a@example.org -c user.name=Test commit -qm words', 'tag v2'):
            subprocess.run(['git', *argv.split()], cwd=self.git, check=True)
        self.cli('export', 'outside/demo', '--tag', 'v2', '--out', 'v2.json')
        req = protocol.load(self.root/'v2.json')
        reply = empty(req)
        lines = source.splitlines()
        reply['answers'][0].update(status='found', claims=[dict(answer='Both arms', citations=[
            dict(path='entry.py', start=2, end=6, text='\n'.join(lines[1:6]))])])
        (self.root/'response.json').write_bytes(core.encode(reply))
        self.cli('build', '--request', 'v2.json')
        page = (self.root/'qa-review/index.html').read_text()
        self.assertIn('Runs only under <code>if a:</code> (<a href="#src-1" title="entry.py">line 2</a>)'
                      ' · then stops (return) at <a href="#src-1" title="entry.py">line 3</a>', page)
        # The branch that does not stop says where it goes next.
        self.assertIn('Runs only under <code>elif b:</code> (<a href="#src-1" title="entry.py">line 4</a>)'
                      ' · then carries on at <a href="#src-1" title="entry.py">line 6</a>', page)
        self.assertEqual(page.count('then carries on'), 1)

    def test_second_reader_is_set_beside_the_first(self):
        from portal import core
        from portal.qa_second import attach
        first, a, ref = self.found()
        second, b, _ = self.found(answer='It never starts a program.')
        second['agent']['name'] = 'other <b>'
        b['claims'].append(dict(answer='It imports subprocess.', citations=[
            dict(path='entry.py', start=1, end=1, text='import subprocess')]))
        second['answers'][0].update(status='not_found', searches=[dict(pattern='zzz', paths=['.'])])
        report = attach(self.check(first), self.check(second))
        counts = report['second']['counts']
        # Shared lines are counted, never called agreement. These two claims contradict.
        self.assertEqual(counts, dict(status_differs=1, shared_lines=1, only_first=0, only_second=1))
        (self.root/'response.json').write_bytes(core.encode(first))
        (self.root/'b.json').write_bytes(core.encode(second))
        self.cli('build', '--second', 'b.json')
        page = (self.root/'qa-review/index.html').read_text()
        self.assertIn('Second AI scanner on the same lines</small></div><p>It never starts a program.</p>', page)
        self.assertIn('AI scanner · other &lt;b&gt; 1</span><small>Second AI scanner on the same lines', page)
        self.assertIn('Only the second AI scanner', page)
        self.assertIn('It imports subprocess.', page)
        self.assertIn('Scanners differ</b> · the second AI scanner answered not found', page)
        self.assertIn('other &lt;b&gt;', page)
        self.assertNotIn('agree', page.lower().replace('disagree', ''))
        self.assertEqual(page.count('<div class="source"'), 1)  # the second reader adds links only
        with self.assertRaises(ValueError):
            attach(self.check(first), self.check(first))
        other = self.check(second)
        other['request'] = dict(other['request'], repo='outside/else')
        with self.assertRaises(ValueError):
            attach(self.check(first), other)

    def test_every_statement_names_its_source(self):
        import re
        from portal.qa_page import render
        from portal.qa_brief import brief
        reply, a, ref = self.found()
        a['claims'].append(dict(answer='It imports a module.', citations=[
            dict(path='entry.py', start=1, end=1, text='import subprocess')]))
        report = self.check(reply)
        page = render(report)
        sections = re.findall(r'<section id="claim-[^"]+">.*?</section>', page, re.S)
        self.assertEqual(len(sections), 2)
        for block in sections:
            self.assertIn('<span class="src ai">', block.split('<p>')[0])
            self.assertIn('AI scanner · fixture 1</span>', block)
        self.assertIn('Every statement on this page was written by an AI scanner unless its label says otherwise.', page)
        self.assertIn('Short answer · AI-written', page)
        rows = brief(report)['questions'][6]['statements']
        self.assertEqual({r['source'] for r in rows}, {'ai_scanner'})
        self.assertEqual(brief(report)['reader']['kind'], 'model')
        # Positive: the scanner saw a program start on the quoted line. Lookalike: the import line has none.
        self.assertEqual([c['scanner_call_sites'] for c in report['answers'][6]['claims']], [1, 0])
        self.assertIn('class="src scan"', sections[0])
        self.assertIn('1 AI scanner and a static scanner on these lines', sections[0])
        self.assertNotIn('class="scanrow"', sections[1])
        self.assertIn('1 AI scanner on these lines', sections[1])

    def test_a_declared_person_is_not_labelled_as_ai(self):
        from portal.qa_page import render
        from portal.qa_brief import brief
        reply, _, _ = self.found()
        reply['agent']['kind'] = 'human'
        report = self.check(reply)
        page = render(report)
        self.assertIn('Person · fixture 1</span>', page)
        self.assertNotIn('class="src ai"', page)
        self.assertIn('No statement on this page is labelled as written by an AI scanner.', page)
        self.assertEqual(brief(report)['questions'][6]['statements'][0]['source'], 'person_self_declared')
        # Negative control: an unknown kind cannot slip through unlabelled.
        for bad in ('robot', '', None):
            reply['agent']['kind'] = bad
            with self.subTest(kind=bad), self.assertRaises(ValueError):
                self.check(reply)

    def test_three_readers_are_all_shown_and_labelled(self):
        from portal import core
        first, _, _ = self.found()
        others = []
        for n, text in ((2, 'It runs echo.'), (3, 'It launches a child process.')):
            reply, _, _ = self.found(answer=text)
            reply['agent'] = dict(name=f'reader{n}', version='x')
            (self.root/f'r{n}.json').write_bytes(core.encode(reply))
            others.append(reply)
        (self.root/'response.json').write_bytes(core.encode(first))
        self.cli('build', '--second', 'r2.json', '--second', 'r3.json')
        page = (self.root/'qa-review/index.html').read_text()
        self.assertIn('AI scanner · reader2 x</span><small>Second AI scanner on the same lines</small></div><p>It runs echo.</p>', page)
        self.assertIn('AI scanner · reader3 x</span><small>AI scanner 3 on the same lines</small></div><p>It launches a child process.</p>', page)
        self.assertIn('3 AI scanners and a static scanner on these lines', page)
        report = core.read(self.root/'qa-review/report.json')
        self.assertEqual([o['agent']['name'] for o in report['others']], ['reader2', 'reader3'])
        self.assertEqual(report['second'], report['others'][0])
        self.cli('build', '--second', 'r2.json', '--second', 'r2.json', '--out', 'twice', status=1)

    def test_only_one_reader_is_marked(self):
        from portal.qa_page import render
        from portal.qa_second import attach
        first, _, _ = self.found()
        report = attach(self.check(first), self.check(empty(self.req)))
        page = render(report)
        self.assertIn('class="solo">one AI scanner only</span>', page)
        self.assertIn('Only this AI scanner</b> quoted this code', page)

    def test_reviews_stay_separate(self):
        from portal import core
        from portal.qa_check import adjudicate, template
        from portal.qa_page import render
        reply, _, _ = self.found()
        report = self.check(reply)
        draft = template(report, 'Ada', 'human')
        self.assertIn('TODO · 7.1 · It starts the echo program.', draft['decisions'][0]['reason'])
        with self.assertRaises(ValueError):  # an untouched template is refused
            adjudicate(self.check(reply), draft)
        model = dict(draft, reviewer='Model R', kind='model')
        model['decisions'] = [dict(draft['decisions'][0], verdict='supported', reason='Line 2 runs echo.')]
        human = dict(draft, decisions=[dict(draft['decisions'][0], verdict='inconclusive',
                                            reason='The caller is not shown.')])
        report = adjudicate(adjudicate(report, model), human)
        claim = report['answers'][6]['claims'][0]
        self.assertEqual(claim['meaning'], 'inconclusive')  # the most severe verdict wins
        self.assertEqual(claim['first_verdict'], 'supported')
        self.assertEqual(report['judgments'], {'inconclusive': 1})
        self.assertEqual(report['reviewers'], [dict(reviewer='Model R', kind='model'),
                                               dict(reviewer='Ada', kind='human')])
        page = render(report)
        self.assertIn('supported according to Model R (model)</span> · Line 2 runs echo.', page)
        self.assertIn('<b>inconclusive according to Ada (human)</b> · The caller is not shown.', page)
        self.assertIn('Reviewer · Ada (human)', page)
        with self.assertRaises(ValueError):  # one reviewer cannot be counted twice
            adjudicate(report, human)
        with self.assertRaises(ValueError):
            adjudicate(self.check(reply), dict(human, kind='robot'))
        (self.root/'response.json').write_bytes(core.encode(reply))
        self.cli('signoff', '--reviewer', 'Ada')
        saved = core.read(self.root/'review.json')
        self.assertEqual(saved, draft)
        self.cli('build', '--review', 'review.json', status=1)
        for name, review in (('m.json', model), ('h.json', human)):
            (self.root/name).write_bytes(core.encode(review))
        self.cli('build', '--review', 'm.json', '--review', 'h.json', '--out', 'signed')
        self.assertIn('Ada (human)', (self.root/'signed/index.html').read_text())

    def release(self, text, tag):
        self.file.write_text(text)
        for argv in ('add .', '-c user.email=a@example.org -c user.name=Test commit -qm next', 'tag '+tag):
            subprocess.run(['git', *argv.split()], cwd=self.git, check=True)
        self.cli('export', 'outside/demo', '--tag', tag, '--out', tag+'.json')
        return protocol.load(self.root/(tag+'.json'))

    def test_release_comparison_tests_quotes_against_both_commits(self):
        from portal import core
        old = 'import subprocess\nsubprocess.run(["echo"])\nprint("kept")\n'
        req1 = self.release(old, 'v2')
        # Indentation and line numbers move. One call is replaced. One line is untouched.
        req2 = self.release('import subprocess\n\nif True:\n    subprocess.run(["curl", "example.org"])\n'
                            '    print("kept")\n', 'v3')

        def reply(req, rows):
            r = empty(req)
            a = next(a for a in r['answers'] if a['id'] == 'processes')
            a.update(status='found', claims=[dict(answer=text, citations=[
                dict(path='entry.py', start=n, end=n, text=quote)]) for text, n, quote in rows])
            return r
        first = reply(req1, [('Starts echo.', 2, 'subprocess.run(["echo"])'), ('Prints.', 3, 'print("kept")')])
        second = reply(req2, [('Starts curl.', 4, '    subprocess.run(["curl", "example.org"])'),
                              ('Prints.', 5, '    print("kept")'), ('Imports.', 1, 'import subprocess')])
        for name, body in (('a.json', first), ('b.json', second)):
            (self.root/name).write_bytes(core.encode(body))
        self.cli('diff', 'a.json', 'b.json', '--old-request', 'v2.json', '--request', 'v3.json')
        diff = core.read(self.root/'qa-diff/diff.json')
        row = diff['questions'][6]
        self.assertEqual(row['change'], 'source_changed')
        self.assertEqual([c['kind'] for c in row['after']], ['source_added', 'kept', 'newly_cited'])
        self.assertEqual([c['kind'] for c in row['before']], ['source_removed', 'kept'])
        self.assertEqual(row['after'][0]['citations'][0]['lines'], ['    subprocess.run(["curl", "example.org"])'])
        self.assertEqual(diff['counts']['unchanged'], 14)
        page = (self.root/'qa-diff/index.html').read_text()
        self.assertIn('+ subprocess.run([&quot;curl&quot;, &quot;example.org&quot;])', page)
        self.assertIn('- subprocess.run([&quot;echo&quot;])', page)
        self.assertIn('Code existed before, newly quoted', page)
        self.assertNotIn('<script', page)
        # The same source read differently is never reported as a source change.
        again = reply(req2, [('Imports.', 1, 'import subprocess')])
        (self.root/'c.json').write_bytes(core.encode(again))
        first_only = reply(req1, [('Prints.', 3, 'print("kept")')])
        (self.root/'d.json').write_bytes(core.encode(first_only))
        self.cli('diff', 'd.json', 'c.json', '--old-request', 'v2.json', '--request', 'v3.json', '--out', 'two')
        self.assertEqual(core.read(self.root/'two/diff.json')['questions'][6]['change'], 'reading_differs')
        self.cli('diff', 'a.json', 'a.json', '--old-request', 'v2.json', '--request', 'v2.json',
                 '--out', 'same', status=1)

    def test_own_code_is_listed_before_documentation(self):
        from portal.qa_page import render
        (self.git/'README.md').write_text('Call subprocess yourself.\n')
        (self.git/'tests').mkdir()
        (self.git/'tests'/'test_entry.py').write_text('import subprocess\n')
        req = self.release(self.file.read_text(), 'v2')
        reply, a, _ = self.found(req)
        search = next(s for s in self.check_with(req, reply)['answers'][6]['searches'] if s['pattern'] == 'subprocess')
        # The uncited import on line 1 of entry.py outranks the README and the test file.
        self.assertEqual(search['examples'][0], dict(path='entry.py', line=1))
        self.assertEqual(search['outside_own_files'], 1)
        self.assertEqual(search['matching_files'], 3)
        # A reader that cites every own-code hit leaves matches in documentation and tests only.
        a['claims'][0]['citations'] = [dict(path='entry.py', start=1, end=2,
                                            text='import subprocess\nsubprocess.run(["echo"])')]
        report = self.check_with(req, reply)
        search = next(s for s in report['answers'][6]['searches'] if s['pattern'] == 'subprocess')
        self.assertTrue(search['outside_citations'])
        self.assertEqual(search['outside_own_files'], 0)
        page = render(report)
        self.assertIn('More to check, in docs or tests only', page)
        self.assertIn('Only in documentation, tests or bundled files', page)

    def check_with(self, req, reply):
        from portal.qa_check import check
        return check(req, reply, self.git)

    def test_summary_states_how_much_was_read(self):
        from portal.qa_page import render
        (self.git/'more.py').write_text('import subprocess\nsubprocess.run(["ls"])\nsubprocess.call(["id"])\n')
        req = self.release(self.file.read_text(), 'v2')
        reply, _, _ = self.found(req)
        page = render(self.check_with(req, reply))
        self.assertIn('The statements draw on 1 of 3 files.', page)
        self.assertIn('Partial · the tool found 2 more call sites in the code that do this kind of thing, 2 of them', page)

    def test_release_comparison_lists_new_calls_nobody_quoted(self):
        from portal import core
        req1 = self.release('import subprocess\nsubprocess.run(["echo"])\n', 'v2')
        (self.git/'extra.py').write_text('import subprocess\nsubprocess.run(["curl", "example.org"])\n')
        req2 = self.release('import subprocess\n\n\nsubprocess.run(["echo"])\n', 'v3')
        for name, req, line in (('a.json', req1, 2), ('b.json', req2, 4)):
            reply, a, ref = self.found(req)
            ref.update(start=line, end=line)
            (self.root/name).write_bytes(core.encode(reply))
        self.cli('diff', 'a.json', 'b.json', '--old-request', 'v2.json', '--request', 'v3.json')
        row = core.read(self.root/'qa-diff/diff.json')['questions'][6]
        # The quoted call only moved. The reader's evidence is unchanged, the tree is not.
        self.assertEqual([c['kind'] for c in row['after']], ['kept'])
        self.assertEqual(row['change'], 'calls_differ')
        self.assertEqual((row['calls']['added'], row['calls']['removed'], row['calls']['uncited']), (1, 0, 1))
        self.assertEqual(row['calls']['examples'][0]['path'], 'extra.py')
        page = (self.root/'qa-diff/index.html').read_text()
        self.assertIn('1 new call site in the code, 1 not quoted in any statement', page)
        self.assertIn('subprocess.run([&quot;curl&quot;, &quot;example.org&quot;])', page)

    def test_brief_for_agents_is_small_and_marks_unreviewed_text(self):
        from portal import core
        first, _, _ = self.found()
        second, _, _ = self.found(answer='It never starts a program.')
        second['agent']['name'] = 'other'
        for name, body in (('response.json', first), ('b.json', second)):
            (self.root/name).write_bytes(core.encode(body))
        self.cli('build', '--second', 'b.json')
        brief = core.read(self.root/'qa-review/brief.json')
        self.assertEqual(brief['schema'], 'software-evidence/qa-brief/1')
        row = brief['questions'][6]
        self.assertEqual(row['statements'][0]['meaning'], 'unreviewed')
        self.assertEqual(row['statements'][0]['lines'], ['entry.py:2-2'])
        self.assertEqual(row['statements'][0]['second_reader_same_lines'], ['It never starts a program.'])
        self.assertEqual(row['uncited_own_code'], dict(calls=0, search_patterns=1))
        self.assertIn('Nothing here proves absence', brief['caution'])
        self.assertNotIn('text', row['statements'][0]['lines'][0])
        # The digest carries no source excerpts. Those stay in the full report.
        self.assertNotIn('subprocess.run', (self.root/'qa-review/brief.json').read_text())
        self.assertLess(len((self.root/'qa-review/brief.json').read_bytes()),
                        len((self.root/'qa-review/report.json').read_bytes()) // 2)


class ProductTrial(unittest.TestCase):
    def test_stored_readings_match_their_pins(self):
        from portal import core
        root = core.DATA/'qa/product'
        pins = core.read(root/'pins.json')
        self.assertEqual(len({(p['repo'], p['tag']) for p in pins}), 6)
        for pin in pins:
            with self.subTest(pin=pin['response']):
                req = protocol.request(pin['repo'], pin['tag'], pin['commit'])
                self.assertEqual(req['request_sha256'], pin['request_sha256'])
                reply = core.read(root/pin['response'])
                protocol.validate(req, reply)
                claims = [c for a in reply['answers'] for c in a['claims']]
                self.assertEqual(len(claims), pin['claims'])
                self.assertEqual(sum(len(c['citations']) for c in claims), pin['citations'])
                self.assertFalse([a['id'] for a in reply['answers'] if a['status'] == 'unsure'])


class ReviewSite(unittest.TestCase):
    """The published section is rebuilt from Git and bound to the stored readings."""
    setUp, cli, check = Repo.setUp, Repo.cli, Repo.check
    found, release = Product.found, Product.release

    def section(self):
        from portal import core, qa_site
        req2 = self.release('import subprocess\n\nsubprocess.run(["echo"])\n', 'v2')
        self.store = self.root/'store'
        self.store.mkdir()
        first, _, _ = self.found()
        second, _, _ = self.found(answer='Another reading.')
        second['agent']['name'] = 'other'
        later, _, ref = self.found(req2)
        ref.update(start=3, end=3)
        for name, body in (('a.json', first), ('b.json', second), ('c.json', later)):
            (self.store/name).write_bytes(core.encode(body))
        (self.git/'LICENSE').write_text('Fixture licence\n')
        plan = dict(version=1, reviews=[dict(slug='demo', repo='outside/demo', tag='v1', response='a.json',
                                            second='b.json', latest_tag='v2')],
                    comparisons=[dict(slug='demo-v1-v2', repo='outside/demo', old_tag='v1', tag='v2',
                                      old_response='a.json', response='c.json')])
        (self.store/'site.json').write_bytes(core.encode(plan))
        return qa_site.assemble({'outside/demo': self.git}, self.store)

    def test_section_is_admitted_only_when_it_binds_to_the_stored_readings(self):
        from portal import core, qa_site
        site = self.section()
        files = {}
        entry = qa_site.publish(files, site, self.store)
        self.assertEqual(entry['order'], ['demo'])
        self.assertEqual(set(files), {'reviews/' + name for name in site})
        self.assertEqual(set(site), {'SHA256SUMS', 'catalog.json', 'index.html', 'demo/index.html',
                                     'demo/report.json', 'demo/brief.json',
                                     'compare/demo-v1-v2/index.html', 'compare/demo-v1-v2/diff.json'})
        page = site['index.html'].decode()
        self.assertIn('Nothing here is a security assessment', page)
        self.assertIn('no reviewer has checked its 1 statement', page)
        self.assertIn('AI scanner · other 1</span>', page)
        self.assertIn(' · second <span class="src ai">', page)
        self.assertIn('href="../index.html">All source reviews', site['demo/index.html'].decode())
        self.assertIn('A newer version exists: v2.', site['demo/index.html'].decode())

        def changed(name, raw):
            other = dict(site, **{name: raw})
            other['SHA256SUMS'] = core.inventory(other)
            return other
        report = core.decode(site['demo/report.json'])
        swapped = dict(report, response_sha256='0'*64)
        for bad in (dict(site, **{'demo/index.html': site['demo/index.html'] + b' '}),  # stale inventory
                    changed('demo/report.json', core.encode(swapped)),                    # not the stored reading
                    changed('demo/brief.json', b'{}\n'),                                   # digest of another report
                    changed('extra.html', b'<p>extra</p>'),                                # unselected page
                    changed('demo/index.html', site['demo/index.html'] + b'<script>x()</script>'),
                    changed('compare/demo-v1-v2/index.html', b'<p>edited</p>'),
                    changed('index.html', site['index.html'] + b' ')):
            with self.assertRaises((ValueError, KeyError)):
                qa_site.publish({}, bad, self.store)
        # A reading edited after the build no longer matches its published report.
        (self.store/'a.json').write_bytes(core.encode(self.found(answer='Edited later.')[0]))
        with self.assertRaises(ValueError):
            qa_site.publish({}, site, self.store)

    def test_licence_of_quoted_source_travels_with_the_review(self):
        from portal import core, qa_site
        (self.git/'LICENSE').write_text('Fixture licence\n')
        for argv in ('add .', '-c user.email=a@example.org -c user.name=Test commit -qm licence', 'tag v9'):
            subprocess.run(['git', *argv.split()], cwd=self.git, check=True)
        self.cli('export', 'outside/demo', '--tag', 'v9', '--out', 'v9.json')
        reply, _, _ = self.found(protocol.load(self.root/'v9.json'))
        store = self.root/'store'
        store.mkdir()
        (store/'a.json').write_bytes(core.encode(reply))
        (store/'site.json').write_bytes(core.encode(dict(version=1, comparisons=[], reviews=[
            dict(slug='demo', repo='outside/demo', tag='v9', response='a.json')])))
        site = qa_site.assemble({'outside/demo': self.git}, store)
        self.assertEqual(site['licenses/demo.txt'], b'Fixture licence\n')
        self.assertIn('href="licenses/demo.txt">Licence of the quoted source', site['index.html'].decode())
        qa_site.publish({}, site, store)
        for slug in ('compare', 'licenses', '../up', 'Upper'):
            (store/'site.json').write_bytes(core.encode(dict(version=1, comparisons=[], reviews=[
                dict(slug=slug, repo='outside/demo', tag='v9', response='a.json')])))
            with self.assertRaises(ValueError):
                qa_site.selection(store)

    def test_combined_site_carries_and_reproduces_the_section(self):
        from unittest.mock import patch
        from portal import core, qa_site
        site = self.section()
        with patch.object(qa_site, 'ROOT', self.store):
            digest = core.build(self.root/'public', *core.load(), reviews_site=site)
            core.verify(self.root/'public', digest)
            files = core._read_tree(self.root/'public')
            self.assertIn(b'href="reviews/index.html"', files['index.html'])
            self.assertEqual({k.removeprefix('reviews/'): v for k, v in files.items()
                              if k.startswith('reviews/')}, site)
            self.assertEqual(core.decode(files['catalog.json'])['reviews']['manifest_sha256'],
                             core.sha(site['SHA256SUMS']))
            (self.root/'public/reviews/demo/index.html').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                core.verify(self.root/'public', digest)
        plain = core.build(self.root/'plain', *core.load())
        self.assertNotIn(b'reviews/index.html', core._read_tree(self.root/'plain')['index.html'])
        self.assertNotEqual(plain, digest)

    def test_selected_pages_match_the_stored_pins(self):
        from portal import core, qa_site
        plan = qa_site.selection()
        pins = {(p['repo'], p['tag']): p for p in core.read(qa_site.ROOT/'pins.json')}
        for row in plan['reviews']:
            reply = core.read(qa_site.ROOT/row['response'])
            self.assertEqual(reply['request_sha256'], pins[row['repo'], row['tag']]['request_sha256'])
        for row in plan['comparisons']:
            for tag, name in ((row['old_tag'], row['old_response']), (row['tag'], row['response'])):
                self.assertEqual(core.read(qa_site.ROOT/name)['request_sha256'],
                                 pins[row['repo'], tag]['request_sha256'])
