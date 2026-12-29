"""The verifier's own synthetic results stay distinct from application reports."""
from html import escape
from unittest import TestCase

from portal import trial_page
from portal.core import decode, encode
from tests.test_behavior_page import _Links


def example():
    origin = dict(repo='publisher/checks',revision='a'*40,run=321,attempt=2)
    rows = []
    for code in ('good','file','tag','control','project','platform','generator','moved_tag',
                 'redated','retained','failed','missing','error'):
        checks = dict(internal_consistency='match',independent_digest='match',source_replay='match',
                      behavioral_replay='match',expectation='supported')
        replay = code in ('good','failed','error','redated')
        if code in ('failed','error'):
            checks.update(expectation=code)
        elif code=='redated':
            checks.update(independent_digest='not_supplied')
        elif code=='moved_tag':
            checks.update(source_replay='unavailable',behavioral_replay='not_run')
        elif code=='retained':
            checks.update(internal_consistency='not_run',independent_digest='mismatch',
                          source_replay='not_run',behavioral_replay='not_run',expectation='unavailable')
        elif not replay:
            checks.update(internal_consistency='mismatch',independent_digest='not_supplied',
                          source_replay='not_run',behavioral_replay='not_run',expectation='unavailable')
        digit = '1' if code in ('good','moved_tag') else '2' if code in ('redated','retained') else '3'
        rows.append(dict(scenario=code,sha256=digit*64,exit_code=0 if replay else 1,
                         verification=checks,reason='reproduced' if replay else 'rejected'))
    return dict(schema='software-evidence/verification-trials/1',origin=origin,
                observed_at='2026-12-29T12:00:00+00:00',generator_sha256='b'*64,
                fixture_commit='c'*40,platform='linux/amd64',image='python:3.12-slim@sha256:'+'d'*64,
                trials=rows)


class TrialPage(TestCase):
    def test_readable_and_linked_without_scripts(self):
        data = example()
        raw = trial_page.render(data)
        self.assertEqual(raw, trial_page.render(decode(encode(data))))
        page = raw.decode()
        html = _Links(page)
        self.assertNotIn('script', html.tags)
        self.assertIn("default-src 'none'", page)
        self.assertIn('width=device-width', page)
        self.assertEqual(len(set(html.ids)), len(html.ids))
        root = 'https://github.com/publisher/checks'
        for url in ('report.json','../projects/index.html',root+'/actions/runs/321/attempts/2',
                    root+'/tree/'+'a'*40,root+'/blob/'+'a'*40+'/tools/verification_trials.py'):
            self.assertIn(url, html.links)
        self.assertTrue(all(link[1:] in html.ids for link in html.links if link.startswith('#')))
        for text in ('Synthetic','Failed','Missing case','Run error','Behavioral replay',
                     'Expectation','Not run','Unavailable',
                     'python3 -B -m tools.verification_trials --out trial-results',
                     data['fixture_commit'],data['generator_sha256'],data['image'],
                     data['platform'],data['observed_at']):
            self.assertIn(text, page)

    def test_read_every_verdict_separately(self):
        data = example()
        html = trial_page.render(data).decode()
        labels = dict(match='Match',mismatch='Mismatch',supported='Supported',unavailable='Unavailable',
                      failed='Failed',error='Run error',not_run='Not run',not_supplied='Not supplied')
        for row in data['trials']:
            block = html.split('id="'+row['scenario']+'"',1)[1].split('</article>',1)[0]
            self.assertIn('Exit '+str(row['exit_code']),block)
            self.assertIn(row['reason'],block)
            self.assertIn(row['sha256'],block)
            for key,value in row['verification'].items():
                self.assertIn('<dt>'+key.replace('_',' ').capitalize()+'</dt>',block)
                self.assertIn('>'+labels[value]+'</dd>',block)
        self.assertIn('6 of 6',html)
        self.assertIn('Original answer',html)
        self.assertIn('Edited answer',html)

    def test_local_run_and_inert_text(self):
        data = example()
        marker = '</code><script>alert("unsafe")</script>'
        data.update(origin=None,image=marker)
        data['trials'][0]['reason']=marker
        html = trial_page.render(data).decode()
        self.assertNotIn('script',_Links(html).tags)
        self.assertNotIn(marker,html)
        self.assertGreaterEqual(html.count(escape(marker)),2)
        self.assertIn('Local run',html)
        self.assertEqual([url for url in _Links(html).links if not url.startswith('#')],['report.json'])

    def test_reject_retargeted_links_and_duplicate_trials(self):
        for field,value in (('repo','wrong/../path'),('revision','"/><script>'),('attempt',True)):
            data = example()
            data['origin'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                trial_page.render(data)
        for key in ('good','../bad'):
            data = example()
            data['trials'][1]['scenario'] = key
            with self.subTest(key=key), self.assertRaises(ValueError):
                trial_page.render(data)
