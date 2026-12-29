"""A generic report must be usable offline and safe for arbitrary repository text."""
from base64 import b64encode
from copy import deepcopy
import hashlib
from html import escape
from html.parser import HTMLParser
import re
from unittest import TestCase

from portal import project_page, project_scan
from portal.project_identity import metadata
from portal.core import decode, encode


def entry(path, source):
    blob = hashlib.sha1(f'blob {len(source)}\0'.encode()+source,usedforsecurity=False).hexdigest()
    return path,blob,source,''


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.links, self.tags = [], [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if 'href' in attrs:
            self.links.append(attrs['href'])


class ProjectPage(TestCase):
    def setUp(self):
        self.repo = 'example/example-app'
        self.path = 'src/worker #1&2.py'
        self.project = dict(id='example',name='Example',repo=self.repo,roots=['src'],
                            tag='v1.0',commit='a'*40)
        self.snapshot = dict(branch='main',commit='b'*40,checked_at='2026-12-28T12:00:00+00:00',
                             latest_tag='v1.0', latest_commit='a'*40)
        release = project_scan.scan('example','a'*40,[
            entry(self.path,b'import subprocess\ndef run():\n    subprocess.run(["private-text"], shell=False)\n'),
            entry('src/empty.c',b'int main(void) { return 0; }'),
            entry('src/bad.py',b'\xff')])
        branch = project_scan.scan('example','b'*40,[
            entry(self.path,b'print("different")\n'),
            entry('src/new.py',b'def child():\n    open("sensitive-path")\n')])
        fields = metadata(None,self.snapshot['checked_at'])
        self.report = dict(schema='software-evidence/project/2',**fields,
                           project=self.project,snapshot=self.snapshot,release=release,branch=branch,
                           changes=dict(added=['src/new.py'],removed=['src/empty.c','src/bad.py'],modified=[self.path]))

    def render(self):
        raw = project_page.render(self.report)
        self.assertEqual(project_page.render(decode(encode(self.report))),raw)
        return raw.decode()

    def test_every_record_has_a_permanent_anchor_and_source(self):
        html = self.render()
        links = Links(html)
        self.assertEqual(len(links.ids),len(set(links.ids)))
        self.assertTrue(all(link[1:] in links.ids for link in links.links if link.startswith('#')))
        for local in ('../index.html','report.json','agent.json','#release','#branch'):
            self.assertIn(local, links.links)
        for rev in ['release','branch']:
            record = self.report[rev]
            self.assertIn(f'https://github.com/{self.repo}/tree/{record["commit"]}',links.links)
            for call in record['calls']:
                self.assertIn(call['id'],links.ids)
                self.assertIn('--report report.json --id '+call['id'],html)
        self.assertIn(f'https://github.com/{self.repo}/blob/{"a"*40}/src/worker%20%231%262.py#L3',links.links)
        self.assertIn('python3 -m portal projects verify --project example --git ../example', html)
        self.assertIn('Matches selected tag.',html)
        self.assertIn('1 added · 1 modified · 2 removed',html)
        self.assertIn('Skipped · Cannot decode as UTF-8',html)
        self.assertIn('Removed · 0 calls',html)
        self.assertIn('data-state="unresolved"',html)
        self.assertIn('data-state="matched"',html)
        self.assertIn('Source only',html)
        self.assertIn('runs no application tests',html)
        self.assertIn('no TRUST.md declaration',html)
        self.assertNotIn('private-text',html)
        self.assertNotIn('sensitive-path',html)

    def test_equal_commits_render_only_once_and_new_releases_leave_pin(self):
        self.snapshot.update(commit='a'*40,latest_tag='v2',latest_commit='f'*40)
        self.report['branch']=deepcopy(self.report['release'])
        self.report['changes']=dict(added=[],removed=[],modified=[])
        html=self.render()
        links=Links(html)
        self.assertEqual(len(links.ids),len(set(links.ids)))
        self.assertEqual(links.ids.count(self.report['release']['calls'][0]['id']),1)
        self.assertIn('Differs from the selected tag',html)
        self.assertIn('v1.0 and Default branch · main',html)
        self.assertIn('No file differences in scope.',html)

    def test_offline_clone_does_not_claim_the_default_branch(self):
        self.snapshot.update(branch='HEAD',latest_tag=None,latest_commit=None)
        html=self.render()
        self.assertIn('Local HEAD',html)
        self.assertIn('Changes from release to local HEAD',html)
        self.assertNotIn('default branch',html.lower())

    def test_empty_scan_and_unknown_latest_release(self):
        self.snapshot.update(latest_tag=None,latest_commit=None)
        self.report['release']=project_scan.scan('example','a'*40,[])
        self.report['changes']=dict(added=['src/new.py',self.path],removed=[],modified=[])
        html=self.render()
        self.assertIn('Empty agent queue',html)
        self.assertIn('No files in scope.',html)
        self.assertIn('Latest GitHub release unknown.',html)

    def test_no_script_or_markup_from_repository_content(self):
        value='</title><script>alert(1)</script><img onerror="x">'
        self.project['name']=value
        self.snapshot['branch']=value
        self.report['branch']['calls'][0]['symbol']=value
        html=self.render()
        doc=Links(html)
        self.assertEqual(doc.tags.count('script'),1)
        self.assertNotIn('img',doc.tags)
        self.assertIn(escape(value),html)
        js=re.search(r'<script>(.*)</script>',html,re.S).group(1)
        digest=b64encode(hashlib.sha256(js.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'",html)
        self.assertNotIn('innerHTML',js)
        self.assertIn("default-src 'none'",html)

    def test_unsafe_links_and_command_arguments_rejected(self):
        for key,value in [('id','app; touch x'),('repo','../repo'),('commit','other')]:
            report=deepcopy(self.report)
            report['project'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                project_page.render(report)
        self.report['release']['calls'][0]['id']='evil" onclick="x'
        with self.assertRaises(ValueError):
            project_page.render(self.report)
