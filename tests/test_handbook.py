"""The guide ships with the verified publication, separate from legacy snapshots."""
from html.parser import HTMLParser
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from urllib.parse import urljoin, urlsplit

from portal import core


class Page(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.links, self.ids, self.current, self.headings = [], [], [], []
        self.feed(raw.decode())

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'id' in a:
            self.ids.append(a['id'])
        if a.get('aria-current') == 'page':
            self.current.append(a['href'])
        if tag == 'h1':
            self.headings.append(tag)
        if tag in ('a', 'link', 'script', 'img'):
            self.links.append(a.get('href') or a['src'])


class Handbook(TestCase):
    def test_all_routes_and_fragments_work_under_the_project_prefix(self):
        files = core.compile_files(*core.load(), with_guide=True)
        pages = {name: Page(raw) for name, raw in files.items()
                 if name.startswith('guide/') and name.endswith('.html')}
        self.assertIn(b'href="guide/index.html"', files['index.html'])
        self.assertIn('guide/cli/index.html', pages)
        self.assertIn('guide/start/index.html', pages)
        self.assertGreaterEqual(len(pages), 9)
        for name, page in pages.items():
            with self.subTest(name=name):
                self.assertEqual(len(page.ids), len(set(page.ids)))
                self.assertEqual(len(page.current), 1)
                self.assertEqual(len(page.headings), 1)
                for link in page.links:
                    if link.startswith('https://'):
                        continue
                    target = urlsplit(urljoin('/software-evidence/' + name, link))
                    self.assertTrue(target.path.startswith('/software-evidence/'), link)
                    path = target.path.removeprefix('/software-evidence/')
                    if path.endswith('/'):
                        path += 'index.html'
                    self.assertIn(path, files.keys(), link)
                    if target.fragment:
                        ids = pages[path].ids if path in pages else re.findall(r'id="([^"]+)"', files[path].decode())
                        self.assertIn(target.fragment, ids, link)

    def test_reproduces_and_rejects_a_rehashed_document(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / 'site'
            pin = core.build(root, *core.load(), with_guide=True)
            core.verify(root, pin)
            files = core._read_tree(root)
            path = 'guide/start/index.html'
            files[path] += b'changed'
            (root / path).write_bytes(files[path])
            (root / 'SHA256SUMS').write_bytes(core.inventory(files))
            with self.assertRaisesRegex(ValueError, 'does not reproduce'):
                core.verify(root)

    def test_frozen_build_stays_separate(self):
        files = core.compile_files(*core.load())
        self.assertNotIn('guide/index.html', files)
        self.assertNotIn(b'href="guide/', files['index.html'])

    def test_published_examples_and_source_links_exist(self):
        import handbook
        root = core.BASE
        paths = {line.split('  ')[1] for line in
                 (root / 'evidence/5b/schedule.sha256').read_text().splitlines()}
        for path, raw in handbook.render().items():
            if not path.endswith('.html'):
                continue
            for link in Page(raw).links:
                if link.startswith(handbook.LIVE):
                    dest = urlsplit(link[len(handbook.LIVE):]).path
                    self.assertIn(dest + ('index.html' if dest.endswith('/') else ''), paths)
                if link.startswith(handbook.REPO + '/blob/main/'):
                    dest = urlsplit(link.split('/blob/main/')[1]).path
                    self.assertTrue((root / dest).is_file(), dest)
