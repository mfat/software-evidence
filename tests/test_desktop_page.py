"""The desktop reader only displays fixed public steps with confirmed observations."""
from copy import deepcopy
from html import escape
from html.parser import HTMLParser
from unittest import TestCase

from portal import desktop_page
from portal.core import decode, encode


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.links = [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if 'href' in attrs:
            self.links.append(attrs['href'])


class DesktopPage(TestCase):
    def setUp(self):
        origin = dict(repo='mfat/software-evidence',revision='e'*40,run=120,attempt=2,job='desktop')
        apps = {}
        for key, tag, asset, path in [
                ('sshpilot','v6.6.10','sshpilot-6.6.10-linux-x86_64.AppImage','src/sshpilot/main.py'),
                ('flickterm','v0.1.16','flickterm-x86_64.AppImage','src/flick-application.c')]:
            cases = [dict(id=ident,question=f'Did {ident} complete?',outcome='pass',
                          observation=f'Observed {key} {ident}.',path=path,line=number)
                     for number,ident in enumerate(('startup','second-tab','exit'),1)]
            apps[key] = dict(tag=tag,commit='a'*40,asset=asset,sha256='b'*64,
                             driver=f'probes/desktop_{key}.py',driver_sha256='c'*64,
                             limit='Synthetic data only.',cases=cases)
        self.report = dict(schema='software-evidence/desktop/1',origin=origin,
                           projects=apps,execution={'stderr':'PRIVATE'})

    def test_exact_evidence_links_and_offline_replay(self):
        raw = desktop_page.render(self.report)
        self.assertEqual(raw,desktop_page.render(decode(encode(self.report))))
        html = raw.decode()
        links = Links(html)
        self.assertEqual(len(links.ids),len(set(links.ids)))
        self.assertTrue(all(url[1:] in links.ids for url in links.links if url.startswith('#')))
        self.assertIn('report.json',links.links)
        repo = 'https://github.com/mfat/software-evidence'
        self.assertIn(f'{repo}/actions/runs/120/attempts/2',links.links)
        self.assertIn('>6</strong> Passed',html)
        self.assertIn('>0</strong> Not run',html)
        self.assertIn('cannot establish that a binary was built from the linked source',html)
        self.assertIn('docker build -f probes/desktop.Dockerfile -t software-evidence-desktop probes',html)
        for key,app in self.report['projects'].items():
            self.assertIn(f'https://github.com/mfat/{key}/releases/tag/{app["tag"]}',links.links)
            self.assertIn(f'{repo}/blob/{"e"*40}/{app["driver"]}',links.links)
            self.assertIn(app['sha256'],html)
            self.assertIn(app['driver_sha256'],html)
            self.assertIn(f'python3 -B -m portal.desktop --project {key} --appimage /path/to/{app["asset"]}',html)
            for case in app['cases']:
                self.assertIn(f'#{key}-{case["id"]}',links.links)
                self.assertIn(f'https://github.com/mfat/{key}/blob/{"a"*40}/{case["path"]}#L{case["line"]}',
                              links.links)
                self.assertIn(case['observation'],html)

    def test_partly_completed_sessions_only_show_measured_steps(self):
        apps = self.report['projects']
        apps['sshpilot']['cases'][1].update(outcome='fail')
        apps['sshpilot']['cases'][2].update(outcome='not_run')
        apps['flickterm']['cases'][2].update(outcome='error')
        html = desktop_page.render(self.report).decode()
        for count,label in [(3,'Passed'),(1,'Failed'),(1,'Not run'),(1,'Run error')]:
            self.assertIn(f'>{count}</strong> {label}',html)
        for app in apps.values():
            for case in app['cases']:
                self.assertIn(case['question'],html)
                self.assertEqual(case['observation'] in html,case['outcome']=='pass')
        self.assertIn('1 of 3 steps passed',html)
        self.assertIn('2 of 3 steps passed',html)

    def test_inert_readable_text_and_no_private_transcript(self):
        pilot = self.report['projects']['sshpilot']
        pilot.update(limit='Synthetic <profiles> & settings.')
        row = pilot['cases'][0]
        row.update(question='What about "A" & B?',observation='</p><script>alert(1)</script>',log='PRIVATE')
        html = desktop_page.render(self.report).decode()
        for text in [row['question'],row['observation'],pilot['limit']]:
            self.assertIn(escape(text),html)
        for text in ['<script',' src=','PRIVATE']:
            self.assertNotIn(text,html)
        self.assertIn("default-src 'none'",html)

    def test_reject_incomplete_reports_and_untrusted_links(self):
        for section,edits in [
                ('origin',[dict(revision='main'),dict(run=True),dict(attempt=0),dict(repo='other'),
                           dict(job='deploy')]),
                ('app',[dict(cases=[]),dict(asset='../test.AppImage'),dict(tag='../../'),
                        dict(driver='probes/desktop_flickterm.py'),dict(sha256='bad'),dict(commit='main')]),
                ('step',[dict(id='exit'),dict(path='src/../../test.py'),dict(line=True),
                         dict(outcome='incomplete'),dict(id='invalid"'),dict(observation='')])]:
            for edit in edits:
                report = deepcopy(self.report)
                app = report['projects']['sshpilot']
                target = {'origin':report['origin'],'app':app,'step':app['cases'][0]}[section]
                target.update(edit)
                with self.subTest(section=section,edit=edit), self.assertRaises(ValueError):
                    desktop_page.render(report)
        del self.report['projects']['flickterm']
        with self.assertRaises(ValueError):
            desktop_page.render(self.report)
