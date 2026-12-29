"""Read a release comparison without scripts. All links must point to the cited records."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from portal import change_page, release_history, release_pair
from portal.core import decode, encode
from tests.test_release_history import FIRST, SECOND, LATER, documents
from tests.test_release_page import Reader


def example(before='v3'):
    with TemporaryDirectory() as folder:
        archive = Path(folder)
        release_history.append(archive, documents('v3', 'd'*40), 'First example.', FIRST)
        original = release_history.append(archive, documents('v4', 'e'*40), 'Second example.', SECOND)
        release_history.correct(archive, original, 'Correction.', 'Clarification.', LATER)
        pair = release_pair.compare(archive, before, 'v4')
    repo = pair['project']['repo']
    root = 'https://github.com/' + repo

    def anchor(commit, line):
        return dict(path='app.py', lines=[line, line], url=f'{root}/blob/{commit}/app.py#L{line}-L{line}')

    a, fix, b = [c*40 for c in 'abc']
    rows = [dict(commit=commit, tag=tag, url=f'{root}/releases/tag/{tag}', contains=commit == b,
                 published_at=f'2026-11-0{i}T10:00:00+00:00')
            for i, (commit, tag) in enumerate([(a, 'v1'), (b, 'v2')], start=1)]
    trace = dict(repo=repo, component='Display', question='When was the count updated?',
                 observed_at='2026-12-28T10:00:00+00:00', releases=rows, before=anchor(a, 1),
                 issue=dict(url=root+'/issues/9', number=9, summary='Old count'),
                 fix=dict(url=f'{root}/commit/{fix}', commit=fix, summary='Refresh the count.'),
                 changes=[dict(fix=anchor(fix, 2), release=anchor(b, 3))],
                 regression=dict(name='test_refresh', status='not_run', fix=anchor(fix, 4), release=anchor(b, 6)),
                 review=[dict(state='open', dependency='counts.py')])
    return dict(pair=pair, trace=trace)


class ChangePage(TestCase):
    def test_separates_source_evidence_from_dated_measurements(self):
        report = example()
        pair, trace = report['pair'], report['trace']
        raw = change_page.render(report)
        self.assertEqual(raw, change_page.render(decode(encode(report))))
        page = Reader(raw)
        self.assertNotIn('script', page.tags)
        self.assertIn('width=device-width', raw.decode())
        self.assertIn("default-src 'none'", raw.decode())
        for link in ['index.html', 'compare.json', 'trace.json', trace['issue']['url'], trace['fix']['url'],
                     trace['before']['url'], trace['changes'][0]['release']['url'], trace['regression']['release']['url'],
                     *[r['url'] for r in trace['releases']]]:
            self.assertIn(link, page.links)
        for label in [trace['question'], pair['question'], 'First release containing the commit', 'test_refresh',
                      'did not run', 'Open review', 'counts.py', 'Commit absent', 'Contains commit', 'Correction']:
            self.assertIn(label, page.text)
        for row in (pair['before'], pair['after']):
            self.assertIn(row['observed_at'], page.dates)
            self.assertIn(row['statement'], page.text)
            self.assertIn(row['source']['url'], page.links)
            for key in ('original', 'latest'):
                self.assertIn(f'versions/{row[key]}/index.html', page.links)
        self.assertNotIn(pair['after']['published_at'], page.dates)

    def test_absent_regression_check_and_no_fallback_for_missing_tag(self):
        report = example()
        report['trace']['regression'] = None
        self.assertIn('No regression test is cited', Reader(change_page.render(report)).text)
        report = example('v0')
        report['trace'] = None
        page = Reader(change_page.render(report))
        self.assertIn('Unavailable', page.text)
        self.assertNotIn('same outcome', page.text)
        self.assertNotIn('trace.json', page.links)
        self.assertEqual(len(page.dates), 1)

    def test_escape_prose_and_reject_wrong_destinations(self):
        report = example()
        trace, pair = report['trace'], report['pair']
        hostile = '</p><img src=x><script>1</script>'
        trace['issue']['summary'] = hostile
        pair.update(question=hostile, review=[dict(state='open', dependency='source_file')])
        page = Reader(change_page.render(report))
        self.assertIn(hostile, page.text)
        self.assertFalse({'img', 'script'} & set(page.tags))
        self.assertIn('source file', page.text)
        for record, field in [(trace['issue'], 'url'), (trace['regression']['release'], 'url'),
                              (trace['fix'], 'url'), (pair['before'], 'latest'), (pair['after']['source'], 'url')]:
            saved = record[field]
            record[field] = 'javascript:alert(1)'
            with self.subTest(field=field), self.assertRaises(ValueError):
                change_page.render(report)
            record[field] = saved

    def test_no_green_claim_for_unsupported_trace(self):
        report = example()
        report['trace']['regression']['status'] = 'passed'
        with self.assertRaises(ValueError):
            change_page.render(report)
        report['trace']['regression'] = None
        report['trace']['releases'][0]['contains'] = True
        with self.assertRaises(ValueError):
            change_page.render(report)
