"""The setup page builds one workflow file. Python and the page's script must produce the same text."""
import json
import re
import shutil
import subprocess
import tomllib
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from portal import qa_config, setup_page, shell, tool

ROOT = Path(__file__).resolve().parents[1]
TOOL = 'mfat/software-evidence'
HARNESS = r'''
const cases = JSON.parse(process.argv[1]), parts = process.argv[2], js = process.argv[3], out = [];
for (const c of cases) {
  const els = {};
  const el = id => els[id] || (els[id] = {id, checked: !!c.checks[id], value: c.vals[id] || '', hidden: false,
      textContent: id === 'parts' ? parts : '', classList: {toggle() {}}, removeAttribute() { delete this.href }});
  global.document = {getElementById: el, addEventListener() {}};
  eval(js);
  const links = {};
  for (const k of ['go-pages', 'go-secret', 'go-file', 'go-runs', 'go-site', 'go-delete']) links[k] = els[k].href || null;
  const key = els['go-key'].href;
  out.push({file: els.file.textContent, links, need: els.need.hidden, agent: els.agent.textContent,
            site: els.site.textContent, secret: els['todo-secret'].hidden, own: els['todo-agent'].hidden,
            wizard: els.wizard.hidden, plain: els.plain.hidden, key});
}
console.log(JSON.stringify(out));
'''
ALL = {'s-python': 1, 's-javascript': 1, 's-typescript': 1, 's-c': 1}


class File(unittest.TestCase):
    def test_every_choice_gives_settings_the_tool_accepts(self):
        for kw in (dict(), dict(static=[]), dict(static=['python', 'c']), dict(agent=True),
                   dict(key=('anthropic', 'model-x')), dict(key=('groq', 'openai/demo')),
                   dict(static=['python'], agent=True, key=('openrouter', 'a/b:free'))):
            with self.subTest(kw=kw):
                text = setup_page.workflow(TOOL, 'a' * 40, **kw)
                block = text.split('  SETTINGS: |\n', 1)[1].split('\njobs:', 1)[0]
                self.assertTrue(all(row.startswith('    ') or not row for row in block.split('\n')))
                config = qa_config.parse(tomllib.loads('\n'.join(row[4:] for row in block.split('\n'))))
                self.assertEqual(config.use, None if 'static' not in kw else tuple(kw['static']))
                names = [r.name for r in config.readers]
                self.assertEqual(names, [n for n, yes in ((setup_page.AGENT, kw.get('agent')),
                                                          ('ai-service', kw.get('key'))) if yes])
                # The job never gets the repository token, and the key appears only when a service is chosen.
                self.assertNotIn('models: read', text)
                self.assertNotIn('github.token', text)
                self.assertEqual('secrets.' in text, bool(kw.get('key')))
                self.assertNotIn('@', re.sub(r'actions/[a-z-]+@[0-9a-f]{40}', '', text))
                self.assertIn('permissions: {}', text)
                self.assertIn('persist-credentials: false', text)
                self.assertNotIn('pull_request', text)

    def test_the_example_is_the_default_file(self):
        self.assertEqual((ROOT / 'examples' / 'review-pages.yml').read_text(), setup_page.workflow(TOOL, 'main'))

    def test_actions_are_pinned_like_this_repository_pins_them(self):
        own = (ROOT / 'examples' / 'repository-pages.yml').read_text()
        for pin in (setup_page.CHECKOUT, setup_page.UPLOAD, setup_page.DEPLOY):
            self.assertIn(pin, own)

    def test_model_names_cannot_break_out_of_the_settings(self):
        for bad in ('a"\nrun = "launch', 'a b', '', 'x' * 101, 'a\\b', "a'b"):
            self.assertIsNone(re.fullmatch(setup_page.MODEL, bad), bad)
            with self.assertRaises(ValueError):
                setup_page.settings(key=('groq', bad))


class Page(unittest.TestCase):
    def setUp(self):
        self.page = setup_page.render().decode()
        self.parts = re.search(r'<script type="application/json" id="parts">(.*?)</script>', self.page, re.S)[1]

    def test_page_has_no_form_allows_one_script_by_hash_and_works_without_it(self):
        self.assertNotIn('<form', self.page)
        self.assertIn("form-action 'none'", self.page)
        self.assertEqual(self.page.count("script-src 'sha256-"), 1)
        self.assertIn('id="wizard" hidden', self.page)
        version = tool.current()['commit'] or 'main'
        # Without the script the default file is still there to copy.
        self.assertIn(shell.e(setup_page.workflow(TOOL, version)), self.page)
        self.assertNotIn('<', self.parts)
        data = json.loads(self.parts)
        self.assertEqual(data['version'], version)
        self.assertEqual(data['tool'], TOOL)
        for href in re.findall(r'href="([^"]+)"', self.page):
            self.assertTrue(href.startswith(('https://github.com/', 'index.html', shell.AGENTS_PAGE, 'licenses/')), href)
        # The only other addresses are where a person gets a key, filled in by the script from this fixed list.
        self.assertEqual(set(data['keys']), set(qa_config.PROVIDERS))
        self.assertTrue(all(link.startswith('https://') for link in data['keys'].values()))

    def test_site_build_includes_the_page_and_the_home_page_links_it(self):
        from portal import home
        self.assertIn(f'href="{setup_page.PAGE}"', home.render(dict(setup=True)).decode())
        # A build without the review section has no setup page and no link to it.
        self.assertNotIn(setup_page.PAGE, home.render({}).decode())

    def test_a_build_without_reviews_has_no_setup_page(self):
        from portal import core
        files = core.compile_files(*core.load())
        self.assertNotIn(setup_page.PAGE, files)
        self.assertNotIn(setup_page.PAGE.encode(), files['index.html'])

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to run the page script')
    def test_the_script_builds_the_same_file_and_links(self):
        cases = [
            dict(checks=ALL, vals=dict(repo='Some-One/my.proj', branch='main'), kw={}),
            dict(checks={'s-python': 1, 'ai-agent': 1, 'ai-key': 1},
                 vals={'repo': 'a/b', 'branch': 'release/1', 'key-provider': 'openrouter', 'key-model': 'vendor/model:free'},
                 kw=dict(static=['python'], agent=True, key=('openrouter', 'vendor/model:free'))),
            dict(checks={'ai-agent': 1}, vals=dict(repo='me/me.github.io', branch='master'), kw=dict(static=[], agent=True)),
            dict(checks=dict(ALL, **{'ai-key': 1}), vals={'repo': 'a/b', 'branch': 'main', 'key-provider': 'groq', 'key-model': 'two words'}, kw=None),
            dict(checks=ALL, vals=dict(repo='no slash', branch='main'), kw=None),
            dict(checks=ALL, vals=dict(repo='a/b"><script>', branch='main'), kw=None),
        ]
        run = subprocess.run(['node', '-e', HARNESS, '--', json.dumps(cases), self.parts, setup_page.JS],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        version = tool.current()['commit'] or 'main'
        for case, got in zip(cases, json.loads(run.stdout), strict=True):
            with self.subTest(case=case['vals']):
                self.assertFalse(got['wizard'])
                self.assertTrue(got['plain'])
                if case['kw'] is None:
                    # Nothing can be opened until the input is valid.
                    self.assertFalse(got['need'])
                    self.assertEqual(set(got['links'].values()), {None})
                    continue
                want = setup_page.workflow(TOOL, version, **case['kw'])
                self.assertEqual(got['file'], want)
                repo, branch = case['vals']['repo'], case['vals']['branch']
                link = urlparse(got['links']['go-file'])
                self.assertEqual((link.netloc, link.path), ('github.com', f'/{repo}/new/{branch}'))
                query = parse_qs(link.query)
                self.assertEqual(query, dict(filename=[setup_page.FILE], value=[want]))
                self.assertLess(len(got['links']['go-file']), 7000)
                self.assertEqual(got['links']['go-pages'], f'https://github.com/{repo}/settings/pages')
                self.assertEqual(got['links']['go-delete'], f'https://github.com/{repo}/delete/{branch}/{setup_page.FILE}')
                self.assertEqual(got['secret'], 'ai-key' not in case['checks'])
                self.assertEqual(got['own'], 'ai-agent' not in case['checks'])
                if 'ai-key' in case['checks']:
                    self.assertEqual(got['key'], 'https://openrouter.ai/keys')
                self.assertIn(f'agent-start {repo}', got['agent'])
                self.assertNotIn('OWNER/REPO', got['agent'])
        sites = [got['links']['go-site'] for got in json.loads(run.stdout)[:3]]
        self.assertEqual(sites, ['https://some-one.github.io/my.proj/', 'https://a.github.io/b/', 'https://me.github.io/'])


if __name__ == '__main__':
    unittest.main()
