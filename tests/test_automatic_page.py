"""Reader checks for current, older and unavailable automatic observations."""
from base64 import b64encode
from hashlib import sha256
from html.parser import HTMLParser
from unittest import TestCase

from portal import automatic_page as page


def entry(number, key='sshpilot', **kwargs):
    row = dict(project=key, tag='v1.3', id='a'*64, commit='c'*40, path='src/one file.py',
               line=36, symbol='send', day='2026-12-28', run=9000+number, attempt=2,
               revision='d'*40, status='behavior', reason='A fixed test passed.',
               findings=['First observation.', 'Second observation.'],
               limit='The test used a simulated service.',
               checks=[dict(line=31, label='The argument uses a flag.', control='Change the flag.')],
               advisory='consistent', behavior='pass', receipt_sha256=f'{number:064x}',
               current=True, driver='probes/check.py')
    row.update(kwargs)
    return row


def render(*rows, archive='e'*40):
    return page.render(dict(entries=list(rows), archive_commit=archive)).decode()


class Markup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.links, self.tags = [], [], []
        self.styles, self.policy = '', ''
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append(tag)
        if 'id' in a:
            self.ids.append(a['id'])
        if tag == 'a':
            self.links.append(a['href'])
        if a.get('http-equiv') == 'Content-Security-Policy':
            self.policy = a['content']

    def handle_data(self, data):
        if self.lasttag == 'style' and ':root' in data:
            self.styles = data


class AutomaticPage(TestCase):
    def test_claims_link_their_release_lines_and_attempts(self):
        source = dict(id='1'*64, kind='source', text='The source calls a launcher.', line=31, cited=False)
        measured = dict(id='2'*64, kind='behavior', text='One launch was requested.', line=36, cited=True)
        rows = [entry(n, 'flickterm', claims=[source, measured], advisory='insufficient',
                      open_question='How does the desktop respond?', findings=['EXCLUDED'])
                for n in (2, 1)]
        html = render(*rows)
        doc = Markup(html)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))
        for row in rows:
            receipt = row['receipt_sha256']
            self.assertEqual(doc.links.count(f'./records/{receipt}.json'), 3)
            for claim in row['claims']:
                anchor = f"claim-{receipt}-{claim['id']}"
                self.assertIn(anchor, doc.ids)
                self.assertIn('#' + anchor, doc.links)
                href = f"https://github.com/mfat/flickterm/blob/{row['commit']}/src/one%20file.py"
                self.assertIn(f"{href}#L{claim['line']}", doc.links)
                self.assertEqual(html.count(claim['text']), 2)
        self.assertEqual(html.count('<span>Cited in the draft</span>'), 2)
        self.assertEqual(html.count('>Simulated test</span>'), 2)
        self.assertEqual(html.count('>Source check</span>'), 2)
        self.assertIn(rows[0]['open_question'], html)
        self.assertIn('Insufficient evidence', html)
        self.assertNotIn('EXCLUDED', html)

    def test_claims_are_inert_and_withheld_checks_publish_no_claim_or_question(self):
        text = '<b onclick="action()">Look</b>'
        claim = dict(id='a'*64, kind='source', text=text, line=12, cited=True, draft='EXCLUDED')
        row = entry(1, claims=[claim], status='source_only', behavior='not_run', driver=None,
                    open_question=text, findings=['EXCLUDED'])
        html = render(row)
        self.assertEqual(html.count('&lt;b onclick=&quot;action()&quot;&gt;Look&lt;/b&gt;'), 2)
        self.assertNotIn(text, html)
        self.assertNotIn('EXCLUDED', html)
        self.assertNotIn('Simulated test', html)
        self.assertIn('Behavior not tested.', html)
        for changes in (dict(status='withheld'), dict(claims=[])):
            html = render(dict(row, **changes))
            self.assertNotIn('claim-', ' '.join(Markup(html).ids))
            self.assertNotIn('Look', html)
            self.assertNotIn('EXCLUDED', html)

    def test_invalid_claims_cannot_imply_unsupported_runtime_results(self):
        claim = dict(id='a'*64, kind='source', text='The source calls a launcher.', line=12, cited=False)
        row = entry(1, status='source_only', behavior='not_run')
        for change in (dict(kind='behavior'), dict(kind='review'), dict(cited=1), dict(text=''),
                       dict(id='bad-target'), dict(line=False), dict(line=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                render(dict(row, claims=[dict(claim, **change)]))
        with self.assertRaises(ValueError):
            render(dict(row, claims=[claim, claim]))
        with self.assertRaises(ValueError):
            render(entry(2, behavior='error', claims=[dict(claim, kind='behavior')]))

    def test_empty_archive(self):
        html = render(archive=None)
        doc = Markup(html)
        self.assertIn('Waiting for the first record', html)
        self.assertNotIn('article', doc.tags)
        self.assertIn('./report.json', doc.links)
        self.assertIn('../agents/index.html', doc.links)
        self.assertIn('../architecture/index.html', doc.links)
        self.assertIn('https://github.com/mfat/software-evidence/blob/main/AUTOMATIC.md', doc.links)
        for app in ('sshpilot', 'flickterm'):
            self.assertIn(app, doc.ids)
            self.assertIn(f'../architecture/index.html#{app}/release/queue', doc.links)
        self.assertFalse(any('/tree/' in url for url in doc.links))

    def test_pinned_links_and_measured_observations(self):
        row = entry(1)
        html = render(row)
        doc = Markup(html)
        self.assertIn(row['receipt_sha256'], doc.ids)
        self.assertIn('./records/' + row['receipt_sha256'] + '.json', doc.links)
        self.assertIn('../architecture/index.html#sshpilot/release/' + row['id'], doc.links)
        source = 'https://github.com/mfat/sshpilot/blob/' + 'c'*40 + '/src/one%20file.py'
        self.assertIn(source + '#L36', doc.links)
        self.assertIn(source + '#L31', doc.links)
        repo = 'https://github.com/mfat/software-evidence'
        self.assertIn(repo + '/blob/' + 'd'*40 + '/probes/check.py', doc.links)
        self.assertIn(repo + '/actions/runs/9001/attempts/2', doc.links)
        self.assertIn(repo + '/tree/' + 'e'*40, doc.links)
        for text in ['Behavior tested', 'Passed', 'Consistent', '28 Dec 2026', row['reason'],
                     *row['findings'], row['limit'], row['checks'][0]['control'], row['checks'][0]['label']]:
            self.assertIn(text, html)
        self.assertEqual(html, render(row))

    def test_withheld_record_leaves_out_draft_and_claims(self):
        row = entry(2, 'flickterm', status='withheld', behavior='error', driver=None,
                    advisory='revise', reason='The test could not run.', findings=['EXCLUDED'],
                    checks=[], draft={'finding': 'EXCLUDED'}, proposal='EXCLUDED')
        html = render(row)
        self.assertNotIn('EXCLUDED', html)
        self.assertNotIn('Inspect test code', html)
        self.assertIn('Revision requested', html)
        self.assertIn('Run error', html)
        self.assertIn('Awaiting explanation.', html)
        self.assertIn('The test could not run.', html)
        self.assertIn('No source check was recorded.', html)
        self.assertIn('https://github.com/mfat/flickterm/blob/', html)

    def test_source_only_and_prior_release_are_distinct(self):
        row = entry(3, status='source_only', advisory='insufficient', behavior='not_run',
                    driver=None, current=False, reason='Only source checks were available.')
        html = render(row)
        self.assertIn('Behavior not tested.', html)
        self.assertIn('Earlier release', html)
        self.assertIn('Insufficient evidence', html)
        self.assertIn('Not run', html)
        self.assertNotIn('Inspect call', html)
        self.assertIn(row['findings'][0], html)

    def test_repeated_call_has_separate_stable_anchors_and_older_runs_collapse(self):
        a, b, c = entry(3), entry(2, 'flickterm'), entry(1, behavior='fail', status='withheld',
                                                            advisory='unavailable')
        html = render(a, b, c)
        doc = Markup(html)
        self.assertEqual(len(doc.ids), len(set(doc.ids)))
        self.assertEqual(doc.tags.count('article'), 3)
        self.assertEqual(html.count('<details class="older">'), 1)
        self.assertLess(html.index('id="' + a['receipt_sha256'] + '"'), html.index('1 earlier result'))
        self.assertLess(html.index('1 earlier result'), html.index('id="' + c['receipt_sha256'] + '"'))
        self.assertIn('Failed', html)
        self.assertIn('Unavailable', html)
        self.assertIn('<strong>2</strong>Behavior tested', html)
        self.assertIn('<strong>1</strong>Withheld', html)

    def test_inert_text_and_restrictive_policy(self):
        text = '<script>alert(1)</script><img src="evil"> & "test"'
        html = render(entry(5, symbol=text, tag=text, path='src/a" onclick="bad.py', reason=text,
                            limit=text, findings=[text], checks=[dict(line=31, label=text, control=text)]))
        doc = Markup(html)
        self.assertNotIn(text, html)
        self.assertEqual(html.count('&lt;script&gt;'), 7)
        self.assertIn('%22%20onclick%3D%22bad.py', html)
        self.assertFalse(set(doc.tags) & {'script', 'img', 'iframe', 'form', 'link'})
        self.assertIn("default-src 'none'", doc.policy)
        self.assertNotIn('unsafe-inline', doc.policy)
        digest = b64encode(sha256(doc.styles.encode()).digest()).decode()
        self.assertIn(f"style-src 'sha256-{digest}'", doc.policy)
        for link in doc.links:
            if link.startswith('#'):
                self.assertIn(link[1:], doc.ids)

    def test_bad_targets_and_duplicate_receipts_are_rejected(self):
        for params in [dict(run='1"'), dict(commit='main'), dict(receipt_sha256='../'),
                       dict(revision='X'*40), dict(project='other'), dict(path='../secret'),
                       dict(driver='/test'), dict(line=True), dict(attempt=0)]:
            with self.subTest(params=params), self.assertRaises(ValueError):
                render(entry(1, **params))
        with self.assertRaises(ValueError):
            render(entry(1), entry(1))
        with self.assertRaises(ValueError):
            render(archive='branch')
