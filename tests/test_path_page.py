"""Read the visible source route back from static HTML, independently of the JSON."""
from unittest import TestCase
from urllib.parse import quote

from portal import path_page
from portal.core import decode, encode
from tools.check_paths import Reader, compare


def example():
    pin = dict(id='example', name='Example', repo='owner/desktop', roots=['.'],
               tag='v1', commit='a' * 40)

    def where(file, line, column, function, name, **extra):
        url = f"https://github.com/owner/desktop/blob/{pin['commit']}/{quote(file)}#L{line}"
        return dict(path=file, line=line, column=column, function=function, name=name, url=url, **extra)

    client, helper = 'src/start.py', 'src/reader #1.py'
    return dict(
        project=pin, observed_at='2026-12-29T12:00:00+00:00',
        origin=dict(repo='publisher/checks', revision='b' * 40, run=42, attempt=1),
        question='Does the original path reach the file reader?',
        steps=[where(client, 3, 11, 'start', 'path', role='parameter'),
               where(client, 4, 5, 'start', 'copy', role='assign'),
               where(client, 5, 10, 'start', 'copy', role='argument'),
               where(helper, 1, 10, 'read', 'item', role='parameter'),
               where(helper, 2, 17, 'read', 'item', role='use')],
        operation=where(helper, 2, 12, 'read', 'open', argument=0),
        review=dict(branch='main', commit='c' * 40, state='review_required'),
        dependencies=[dict(path=client, sha256='d' * 64, branch_sha256='e' * 64, status='modified'),
                      dict(path=helper, sha256='f' * 64, branch_sha256='f' * 64, status='unchanged')],
        limits='Source only. Opening the file & later handling remain untested.',
        replay='python3 -B -m portal projects verify-path --project example --git ../example --report path.json')


class PathPage(TestCase):
    def test_reader_recovers_the_same_steps_operation_and_limits(self):
        record = example()
        raw = path_page.render(record)
        self.assertEqual(path_page.render(decode(encode(record))), raw)
        reader = Reader(raw)
        self.assertEqual(reader.recover(), (record['steps'], record['operation']))
        self.assertEqual(reader.fields['question'], record['question'])
        self.assertEqual(reader.fields['limits'], record['limits'])
        self.assertEqual(reader.fields['recipe'], record['replay'])
        self.assertEqual(reader.fields['state'].lower().replace(' ', '_'), record['review']['state'])
        self.assertNotIn('script', reader.tags)
        for link in ('index.html', 'path.json', 'https://github.com/publisher/checks/actions/runs/42/attempts/1',
                     'https://github.com/publisher/checks/tree/' + 'b' * 40,
                     'https://github.com/owner/desktop/tree/' + 'c' * 40):
            self.assertIn(link, reader.links)
        for text in ('default-src \'none\'', 'width=device-width', 'd' * 64, 'e' * 64, 'f' * 64, 'Modified'):
            self.assertIn(text, raw.decode())

    def test_compare_checks_visible_details_independently_of_rendering(self):
        record = dict(example(), runtime='not_run')
        raw = path_page.render(record)
        self.assertEqual(compare(raw, record)['steps'], record['steps'])
        for before, after in ((b'file reader?', b'network?'), (b'Source only.', b'Guaranteed.'),
                              (b'Review required', b'Unchanged'), (b'class="argument">0', b'class="argument">1'),
                              (b'class="name">item', b'class="name">other'), (b'#L4', b'#L5')):
            with self.subTest(before=before), self.assertRaises(ValueError):
                compare(raw.replace(before, after), record)

    def test_local_label_and_unchanged_branch(self):
        record = example()
        record['origin'] = None
        record['dependencies'] = record['dependencies'][1:]
        record['review'].update(state='unchanged', branch='HEAD')
        raw = path_page.render(record)
        self.assertEqual(Reader(raw).fields['state'], 'Unchanged')
        self.assertIn('Local run', raw.decode())
        self.assertNotIn('/actions/runs/', raw.decode())

    def test_removed_and_unavailable_dependencies_stay_visible(self):
        record = example()
        for dep, status in zip(record['dependencies'], ('removed', 'unavailable')):
            dep.update(status=status, branch_sha256=None)
        raw = path_page.render(record)
        self.assertEqual(Reader(raw).fields['state'], 'Review required')
        self.assertIn('Removed', raw.decode())
        self.assertIn('Unavailable', raw.decode())
        self.assertNotIn('None', raw.decode())

    def test_unsafe_markup_is_text_and_links_must_match_the_pin(self):
        record = example()
        record['question'] = '</h1><script>bad()</script>'
        record['limits'] = '<img src=x> & "quotes"'
        reader = Reader(path_page.render(record))
        self.assertEqual(reader.fields['question'], record['question'])
        self.assertEqual(reader.fields['limits'], record['limits'])
        self.assertFalse({'script', 'img'} & set(reader.tags))
        for bad in ('javascript:alert(1)', record['steps'][0]['url'].replace('a' * 40, 'main')):
            record['steps'][0]['url'] = bad
            with self.assertRaises(ValueError):
                path_page.render(record)
