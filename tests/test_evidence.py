import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from html.parser import HTMLParser
from portal.core import load, build, verify, compile_files, encode, inventory, sha, read, DATA, BASE
from portal.refresh import check_excerpts
from tests.test_trust import profile


class Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.scripts = []
        self.ids = set()
        self.panels = {}
        self.current = ''
        self.policies = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a':
            self.links.append(attrs)
        if tag == 'article':
            self.current = attrs['data-id']
            self.panels[self.current] = []
        if tag == 'section':
            self.panels[self.current].append(attrs['data-tab'])
        if tag == 'details':
            self.ids.add(attrs['id'])
        if tag == 'script':
            self.scripts.append(attrs)
        if tag == 'meta' and attrs.get('http-equiv') == 'Content-Security-Policy':
            self.policies.append(attrs['content'])


class OutputChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'dist'
        self.data, self.snap = load()

    def test_public_pages(self):
        build(self.root, self.data, self.snap, no_trust=True)
        self.assertEqual(verify(self.root)['declarations'], 'off')
        self.assertFalse(list(self.root.rglob('trust.md')))
        self.assertNotIn('example.invalid', (self.root/'answers.html').read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            verify(self.root, trust=True)

    def test_default_and_explicit_omission_are_identical_without_optional_packages(self):
        with patch('portal.core.make_declaration', side_effect=AssertionError('Unexpected declaration')):
            expected = compile_files(self.data, self.snap, no_trust=True)
            self.assertEqual(compile_files(self.data, self.snap), expected)
        self.assertNotIn('declarations', json.loads(expected['catalog.json']))
        for name, raw in expected.items():
            self.assertFalse(name.lower().endswith('trust.md'))
            if name.endswith('.html'):
                self.assertNotIn(b'TRUST.md', raw)
                self.assertNotIn(b'trust.md', raw)
                self.assertNotIn(b'example.invalid', raw)
        cli = [sys.executable, '-B', '-S', '-m', 'portal']
        subprocess.run([*cli, 'build', '--out', self.root], cwd=BASE, capture_output=True, check=True)
        report = subprocess.run([*cli, 'verify', '--site', self.root], cwd=BASE, capture_output=True, check=True)
        self.assertEqual(json.loads(report.stdout)['reference_validator'], 'not_run')
        self.assertEqual(verify(self.root)['manifest_sha256'], sha(expected['SHA256SUMS']))

    def test_reject_demo_catalog_even_with_recomputed_manifest(self):
        build(self.root, self.data, self.snap)
        path = self.root / 'catalog.json'
        path.write_bytes(encode(dict(read(path), trust='demo')))
        files = {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        (self.root / 'SHA256SUMS').write_bytes(inventory(files))
        with self.assertRaisesRegex(ValueError, 'Unknown declaration mode'):
            verify(self.root)

    def test_profile_choice_cannot_silently_downgrade_to_default(self):
        profiles = {k: profile() for k in self.data['projects']}
        with self.assertRaises(ValueError):
            compile_files(self.data, self.snap, profiles=profiles, no_trust=True)
        for bad in ([], {}, {'sshpilot': profile()}, dict(profiles, sshpilot=None)):
            with self.assertRaises(ValueError):
                compile_files(self.data, self.snap, profiles=bad)
        build(self.root, self.data, self.snap)
        with self.assertRaisesRegex(ValueError, 'omits declarations'):
            verify(self.root, profiles=profiles)

    def test_fork_cannot_inherit_archived_declarations_from_a_checked_in_profile(self):
        from portal.core import _archive_publisher
        projects = self.data['projects']
        profiles = read(DATA / 'publishers.json')
        self.assertTrue(_archive_publisher(projects, profiles))
        profiles['sshpilot']['base_url'] += '/'
        self.assertTrue(_archive_publisher(projects, profiles))
        with patch('portal.core.read', return_value=profiles):
            fork = dict(projects, sshpilot=dict(projects['sshpilot'], repo='others/sshpilot'))
            self.assertFalse(_archive_publisher(fork, profiles))
            public_url = profiles['sshpilot']['base_url']
            profiles['sshpilot']['base_url'] = 'https://others.github.io/evidence'
            self.assertFalse(_archive_publisher(projects, profiles))
            profiles['sshpilot']['base_url'] = public_url
            profiles['sshpilot']['produced_by']['humans'][0]['name'] = 'Other maintainer'
            self.assertFalse(_archive_publisher(projects, profiles))

    def test_reader_links_and_downloads(self):
        build(self.root, self.data, self.snap)
        # The question reader and one page per answer. The front page is checked in tests.test_shell.
        pages = [self.root/'answers.html'] + [p for p in self.root.rglob('index.html') if p.parent != self.root]
        self.assertEqual(len(pages),7)
        for path in pages:
            parsed = Scan()
            html = path.read_text(encoding='utf-8')
            parsed.feed(html)
            self.assertEqual(parsed.scripts, [{}])
            script = html.split('<script>')[1].split('</script>')[0]
            csp = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            self.assertIn('sha256-'+csp,parsed.policies[0])
            for a in parsed.links:
                url = a['href']
                if url.startswith('#'):
                    part = url[1:].split('/')
                    self.assertIn(part[0],parsed.panels)
                    if len(part)>1:
                        self.assertIn(part[1],parsed.panels[part[0]])
                    if len(part)>2:
                        self.assertIn(f'src-{part[0]}-{part[2]}',parsed.ids)
                elif 'download' in a:
                    raw = base64.b64decode(url.split(',',1)[1],validate=True)
                    self.assertTrue(a['download'].endswith('.json'))
                    self.assertEqual(len(list(self.root.glob('*/records/'+sha(raw)+'.json'))),1)
                elif not url.startswith('https://github.com/'):
                    self.assertIn((path.parent/url.split('#')[0]).resolve(),
                                  {self.root/name for name in ('index.html','answers.html','for-ai-agents.html',
                                                               'licenses/lucide.txt')})

    def test_replacing_html_and_sums_detected(self):
        build(self.root, self.data, self.snap)
        (self.root/'index.html').write_text('substitute text')
        files={p.relative_to(self.root).as_posix():p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        (self.root/'SHA256SUMS').write_bytes(inventory(files))
        with self.assertRaisesRegex(ValueError,'reproduce'):
            verify(self.root)

    @unittest.skipUnless(all(importlib.util.find_spec(x) for x in ('yaml','jsonschema')), 'optional TRUST.md packages')
    def test_configured_publisher(self):
        profiles = {k: profile() for k in self.data['projects']}
        pin = build(self.root, self.data, self.snap, profiles=profiles)
        report = verify(self.root, pin, trust=True)
        self.assertEqual(report['reference_validator'], 'pass')
        self.assertEqual(report['publisher_profile'], 'not_supplied')
        self.assertNotIn('history', read(self.root / 'catalog.json'))
        self.assertFalse((self.root / 'history').exists())
        html = (self.root / 'answers.html').read_text()
        self.assertNotIn('href="history/index.html"', html)
        links = Scan()
        links.feed(html)
        downloads = [a for a in links.links if a.get('download', '').endswith('-trust.md')]
        self.assertEqual(len(downloads), len(self.data['entries']))
        for a in downloads:
            key = a['download'].removesuffix('-trust.md')
            self.assertEqual(base64.b64decode(a['href'].split(',',1)[1], validate=True),
                             (self.root / key / 'trust.md').read_bytes())
        path = self.root.parent / 'profiles.json'
        path.write_bytes(encode(profiles))
        cli = [sys.executable, '-B', '-m', 'portal', 'verify', '--site', self.root, '--profiles', path]
        verified = subprocess.run(cli, cwd=BASE, capture_output=True, check=True)
        self.assertEqual(json.loads(verified.stdout)['publisher_profile'], 'match')
        published = subprocess.run([*cli, '--published'], cwd=BASE, capture_output=True)
        self.assertNotEqual(published.returncode, 0)
        self.assertIn(b'configured publisher profiles', published.stderr)
        # Same evidence with a different publisher is structurally valid but
        # must fail against the operator's independent publisher configuration.
        profiles['sshpilot']['produced_by']['humans'][0]['name'] = 'Another publisher'
        with self.assertRaisesRegex(ValueError, 'reproduce'):
            verify(self.root, profiles=profiles)
        build(self.root, self.data, self.snap)
        self.assertFalse(list(self.root.rglob('trust.md')))
        self.assertNotIn('declarations', read(self.root / 'catalog.json'))

    @unittest.skipUnless(all(importlib.util.find_spec(x) for x in ('yaml','jsonschema')), 'optional TRUST.md packages')
    def test_public_declarations_cover_each_index_and_do_not_drift(self):
        import yaml
        profiles = read(DATA/'publishers.json')
        build(self.root, self.data, self.snap, profiles=profiles)
        catalog = read(self.root/'catalog.json')
        self.assertEqual(catalog['trust'], 'publisher')
        self.assertEqual(catalog['history'], 'history/catalog.json')
        self.assertEqual(verify(self.root, profiles=profiles)['publisher_profile'], 'match')
        self.assertEqual(set(catalog['declarations']), set(catalog['indexes']))
        old = {}
        for key, path in catalog['declarations'].items():
            raw = (self.root/path).read_bytes()
            old[key] = raw
            item = yaml.safe_load(raw.decode().split('\n---\n')[0])
            self.assertEqual(item['canonical'], 'https://mfat.github.io/software-evidence/'+key+'/trust.md')
            self.assertEqual(item['assessments'], [])
            self.assertNotIn(b'example.invalid', raw)
            index_hash = catalog['indexes'][key]
            self.assertEqual(item['companions']['claim_records'],
                f'/software-evidence/{key}/indexes/{index_hash}.json')
            refs = read(self.root/key/'evidence.json')['claims']
            self.assertEqual([s['snapshot']['digest']['value'] for s in item['subjects']],
                             [r['digest'] for r in refs])
            for ref in refs:
                claim = self.root/key/'claims'/ref['digest']/'index.html'
                self.assertIn('href="../../trust.md"', claim.read_text(encoding='utf-8'))
            self.assertIn('href="'+path+'"', (self.root/'answers.html').read_text(encoding='utf-8'))
            self.snap[key]['checked_at'] = '2027-01-01T12:34:56+00:00'
            self.snap[key]['main_files'].clear()
        build(self.root, self.data, self.snap, profiles=profiles)
        for key, raw in old.items():
            self.assertEqual((self.root/key/'trust.md').read_bytes(), raw)
        self.assertIn('Review needed', (self.root/'answers.html').read_text(encoding='utf-8'))

    def test_github_bytes(self):
        raw=b'first\nsecond\nthird'
        oid=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw,usedforsecurity=False).hexdigest()
        answer = dict(sha=oid, encoding='base64', content=base64.encodebytes(raw).decode(), size=len(raw))
        calls=[]
        def get(repo, endpoint):
            calls.append(endpoint)
            return answer
        ref=dict(path='app.py',blob=oid,lines=[2,3],excerpt='second\nthird')
        check_excerpts(get,'org/app',[ref,ref])
        self.assertEqual(calls,['git/blobs/'+oid])
        for invalid in (dict(excerpt='changed'),dict(lines=[0,3]),dict(lines=[2,4])):
            with self.assertRaises(ValueError):
                check_excerpts(get,'org/app',[dict(ref,**invalid)])
        answer['content']=base64.b64encode(raw.upper()).decode()
        with self.assertRaisesRegex(ValueError, 'identity'):
            check_excerpts(get,'org/app',[ref])
