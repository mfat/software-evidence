"""The shared look: colours for older pages, the site bar, the front page and the guide for AI assistants."""
import hashlib
import re
from base64 import b64encode
from unittest import TestCase
from urllib.parse import urljoin, urlsplit

from portal import assistants, core, home, shell

PAGE = ('<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'style-src \'unsafe-inline\'"><style>a{color:#105f49;background:white}.pass{color:#105f49}'
        '.shade{box-shadow:0 1px #163b2705}</style></head><body><p style="color:#833605">x</p>'
        '<script>const late = \'<i style="color:#105f49">\';</script></body></html>')


class Colours(TestCase):
    def test_fixed_colours_become_shared_ones(self):
        out = shell.wrap(PAGE, '../')
        self.assertIn('a{color:var(--se-accent);background:var(--se-surface)}', out)
        self.assertIn('<p style="color:var(--se-amber)">', out)
        # A rule named for a passing result keeps green instead of the brand colour.
        self.assertIn('.pass{color:var(--se-green)}', out)

    def test_scripts_and_transparent_colours_stay_as_written(self):
        out = shell.wrap(PAGE, '../')
        # Lookalike: the same style text inside a script must not change, or its hash would break.
        self.assertIn('<script>const late = \'<i style="color:#105f49">\';</script>', out)
        self.assertIn('box-shadow:0 1px #163b2705', out)

    def test_every_shared_colour_is_defined_for_light_and_dark(self):
        self.assertEqual(shell.LIGHT.keys(), shell.DARK.keys())
        used = set(re.findall(r'var\(--se-([a-z]+)\)', shell.wrap(PAGE, '../') + shell.STYLE + shell.BAR))
        self.assertLessEqual(used, shell.LIGHT.keys())

    def test_a_hashed_style_sheet_gets_its_new_hash(self):
        css = 'a{color:#105f49}'
        old = b64encode(hashlib.sha256(css.encode()).digest()).decode()
        page = (f'<html><head><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
                f'style-src \'sha256-{old}\'"><style>{css}</style></head><body></body></html>')
        out = shell.wrap(page, '../')
        sheet = out.split('<style>')[1].split('</style>')[0]
        self.assertEqual(out.count('<style>'), 1)
        self.assertIn("style-src 'sha256-" + b64encode(hashlib.sha256(sheet.encode()).digest()).decode() + "'", out)
        self.assertNotIn(old, out)
        self.assertNotIn(' style="', out)  # a hashed policy blocks style attributes

    def test_wrap_runs_once_and_rejects_fragments(self):
        once = shell.wrap(PAGE, '../')
        self.assertEqual(shell.wrap(once, '../'), once)
        self.assertEqual(shell.wrap(PAGE.encode(), '../'), once.encode())
        for broken in ('<p>no page</p>', PAGE.replace('</head>', ''), PAGE + '</body>'):
            with self.subTest(broken=broken[-20:]), self.assertRaises(ValueError):
                shell.wrap(broken, '../')

    def test_a_local_page_links_nowhere_outside(self):
        out = shell.wrap(PAGE, None, external=False)
        self.assertEqual(re.findall(r'href="([^"]+)"', out), [])
        self.assertTrue(any('://' in link for link in shell.links('../')))
        self.assertFalse(any('://' in link for link in shell.links('../', external=False)))


class Site(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = core.compile_files(*core.load(), with_guide=True, with_releases=True)

    def test_front_page_always_has_the_four_sections(self):
        bare = home.render({}).decode()
        full = self.files['index.html'].decode()
        for page in (bare, full):
            for key, _ in shell.SECTIONS:
                self.assertEqual(page.count(f'id="{key}"'), 1)
        self.assertIn('This build has no code reviews', bare)
        self.assertNotIn('href="answers.html"', bare)
        self.assertIn('href="answers.html"', full)
        self.assertIn('href="guide/index.html"', full)

    def test_inline_script_is_allowed_by_its_hash_only(self):
        for name in ('index.html', assistants.PAGE):
            page = self.files[name].decode()
            script = page.split('<script>')[1].split('</script>')[0]
            digest = b64encode(hashlib.sha256(script.encode()).digest()).decode()
            self.assertIn(f"script-src 'sha256-{digest}'", page)
            self.assertNotIn("script-src 'unsafe-inline'", page)

    def test_every_site_link_and_fragment_resolves(self):
        ids = {name: set(re.findall(r'\bid="([^"]+)"', raw.decode()))
               for name, raw in self.files.items() if name.endswith('.html')}
        dressed = [name for name, raw in self.files.items() if name.endswith('.html') and shell.MARK.encode() in raw]
        self.assertGreater(len(dressed), 20)
        for name in dressed:
            depth = name.count('/')
            for link in shell.links('../' * depth):
                if '://' in link:
                    continue
                target = urlsplit(urljoin('/site/' + name, link))
                path = target.path.removeprefix('/site/')
                with self.subTest(page=name, link=link):
                    self.assertIn(path, self.files)
                    if target.fragment:
                        self.assertIn(target.fragment, ids[path])
        for name in ('index.html', assistants.PAGE):
            for link in re.findall(r'href="([^"#:]+)(?:#[^"]*)?"', self.files[name].decode()):
                self.assertIn(link, self.files, link)

    def test_retained_release_pages_keep_their_recorded_bytes(self):
        # Their hashes are stored in the append-only release entries, so they are never restyled.
        pinned = [name for name in self.files if name.startswith('releases/') and name.endswith('.html')
                  and name != 'releases/compare.html']
        self.assertTrue(pinned)
        for name in pinned:
            self.assertNotIn(shell.MARK.encode(), self.files[name], name)


class Assistants(TestCase):
    def test_guide_names_data_only_when_reviews_exist(self):
        empty = assistants.guide({}).decode()
        self.assertIn('This build has no code reviews.', empty)
        self.assertNotIn('brief.json', empty)
        self.assertIn('Never say an app is safe', empty)
        self.assertIn('relative to the folder that holds this file', empty)

    def test_guide_and_page_use_the_published_address(self):
        import json
        catalog = dict(reviews=[dict(slug='demo', repo='owner/demo', tag='v1', commit='a' * 40, claims=3,
                                     unreviewed=1)], comparisons=[])
        reviews = {'catalog.json': json.dumps(catalog).encode()}
        text = assistants.guide(dict(reviews=True), reviews, 'https://example.invalid/site/').decode()
        self.assertIn('[owner/demo v1](https://example.invalid/site/reviews/demo/brief.json): 3 statements, '
                      '2 checked by a reviewer.', text)
        self.assertNotIn('relative to the folder', text)
        page = assistants.render(dict(reviews=True), reviews, 'https://example.invalid/site/').decode()
        self.assertIn('read https://example.invalid/site/llms.txt', page)
        self.assertIn('Before I install owner/demo,', page)
        # Without a recorded address the page must say so instead of inventing one.
        local = assistants.render({}, None, None).decode()
        self.assertIn('does not record its public address', local)
        self.assertNotIn('https://example.invalid', local)
        self.assertNotIn('mfat.github.io', local)
