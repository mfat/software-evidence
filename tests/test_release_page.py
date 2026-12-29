"""Read the archived pages as a visitor, without using a script or the site root."""
from html.parser import HTMLParser
from unittest import TestCase

from portal import release_page
from portal.core import decode, encode


class Reader(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.links, self.tags, self.words, self.dates = [], [], [], []
        self.feed(raw.decode())
        self.close()
        self.text = ' '.join(self.words)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == 'a':
            self.links.append(dict(attrs)['href'])
        if tag == 'time':
            self.dates.append(dict(attrs)['datetime'])

    def handle_data(self, data):
        self.words.append(data)


def example():
    project = dict(id='sample', name='Sample', repo='owner/sample')
    question = 'Does the example match?'
    time = '2026-12-28T12:00:00+00:00'
    earlier = dict(id='1' * 64, kind='release', tag='v1', commit='a' * 40, published_at=time,
                   observed_at=time, status='supported', statement='First note', reason=None,
                   corrects=None, files={})
    original = dict(earlier, id='2' * 64, tag='v2', commit='b' * 40, statement='Original note')
    corrected = dict(original, id='3' * 64, kind='correction', corrects=original['id'],
                     published_at='2026-12-29T13:00:00+00:00', statement='Amended note',
                     reason='The earlier wording omitted the control.')
    catalog = dict(schema='software-evidence/releases/1', project=project, question=question,
                   entries=[earlier, original, corrected], missing=['v0'], demo=True)
    answer = dict(project=dict(project, tag=original['tag'], commit=original['commit']),
                  question=question, status=original['status'], observed_at=time, answer='Measured answer',
                  limit='Only these two inputs were tested.',
                  source=dict(path='src/app.py', function='matches', line=13, end=14),
                  cases=[dict(input='"example"', expected='true', outcome='pass', control=False),
                         dict(input='"other"', expected='false', outcome='pass', control=True)])
    return catalog, answer


class ReleasePage(TestCase):
    def test_history_exposes_both_publications_and_the_correction(self):
        catalog, _ = example()
        a, b, correction = catalog['entries']
        raw = release_page.index(catalog)
        self.assertEqual(raw, release_page.index(decode(encode(catalog))))
        reader = Reader(raw)
        self.assertLess(reader.text.index(correction['statement']), reader.text.index(b['statement']))
        self.assertLess(reader.text.index(b['statement']), reader.text.index(a['statement']))
        for label in ('v0', 'Unavailable', 'v1', 'v2', 'Correction', 'Superseded',
                      'Publication rehearsal', correction['reason']):
            self.assertIn(label, reader.text)
        self.assertEqual(set(reader.links), {'catalog.json'} |
                         {f"versions/{r['id']}/{file}" for r in catalog['entries']
                          for file in ('index.html', 'record.json')})
        self.assertEqual(reader.dates[:2], [correction['published_at'], b['observed_at']])
        self.assertIn('default-src \'none\'', raw.decode())
        self.assertIn('width=device-width', raw.decode())
        self.assertNotIn('script', reader.tags)

    def test_detail_links_every_local_file_and_separates_publisher_and_measurement(self):
        catalog, answer = example()
        _, original, correction = catalog['entries']
        all_files = {'record.json', 'answer.json', 'plan.json', 'result.json', 'source.json',
                     'request.json', 'reply.json', 'report.json', '../../index.html'}
        old = Reader(release_page.detail(original, answer))
        self.assertEqual(set(old.links), all_files)
        self.assertNotIn('Publication rehearsal', old.text)
        self.assertNotIn(correction['statement'], old.text)
        page = Reader(release_page.detail(correction, answer, demo=True))
        self.assertEqual(set(page.links), all_files | {f"../{original['id']}/index.html"})
        self.assertEqual(page.dates, [correction['published_at'], original['observed_at']])
        for text in (answer['limit'], 'Example', 'Control', 'Publication rehearsal',
                     'src/app.py', 'lines 13-14', correction['reason'], original['commit']):
            self.assertIn(text, page.text)
        order = ['Publisher statement', correction['statement'], 'Recorded test result', answer['answer']]
        positions = [page.text.index(item) for item in order]
        self.assertEqual(positions, sorted(positions))

    def test_failure_and_run_error_remain_distinct(self):
        catalog, answer = example()
        for status, outcome, label in [('failed', 'fail', 'Expectation failed'),
                                       ('error', 'error', 'Run error')]:
            row = dict(catalog['entries'][0], tag='v2', commit='b'*40, status=status)
            answer.update(status=status)
            answer['cases'][1]['outcome'] = outcome
            page = Reader(release_page.detail(row, answer))
            self.assertIn(label, page.text)
            self.assertNotIn('Test pair passed', page.text)
            with self.assertRaises(ValueError):
                release_page.detail(dict(row, tag='v3'), answer)

    def test_untrusted_data_is_text_and_digests_cannot_escape_the_directory(self):
        catalog, answer = example()
        bad = '</p><script>evil()</script><img src=x>'
        correction = catalog['entries'][-1]
        correction.update(statement=bad, reason=bad)
        answer['source']['path'] = bad
        for raw in (release_page.index(catalog), release_page.detail(correction, answer)):
            reader = Reader(raw)
            self.assertIn(bad, reader.text)
            self.assertFalse({'img', 'script'} & set(reader.tags))
        for field in ('id', 'corrects'):
            invalid = dict(correction, **{field: '../../other'})
            with self.assertRaises(ValueError):
                release_page.detail(invalid, answer)
            with self.assertRaises(ValueError):
                release_page.index(dict(catalog, entries=[invalid]))
