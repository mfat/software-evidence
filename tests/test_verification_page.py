"""The same five checks and replay identity must survive every static view."""
from copy import deepcopy
from html import escape
from unittest import TestCase

from portal import answer_page, behavior_page, project_page, project_scan, project_site, projects
from portal.core import decode
from tests.test_answer_page import example
from tests.test_behavior_proposal_page import fixture
from tests.test_project_page import Links, entry


class VerificationPage(TestCase):
    def setUp(self):
        data = example()
        project = data['project']
        snapshot = dict(branch='main',commit='c'*40,checked_at=data['observed_at'],
                        latest_tag=project['tag'],latest_commit=project['commit'])
        files = [entry('lib/sample.py',b'open("example")')]
        release,branch = (project_scan.scan(project['id'],pin['commit'],files)
                          for pin in (project,snapshot))
        self.source = projects.assemble(project,snapshot,release,branch,origin=data['origin'])

    def test_each_view_distinguishes_the_measurement_from_local_checks(self):
        for renderer,data,expectation in ((project_page,self.source,'Not applicable'),
                                          (behavior_page,fixture(),'Failed'),
                                          (answer_page,example(),'Supported')):
            with self.subTest(view=renderer.__name__):
                page = renderer.render(data).decode()
                links = Links(page).links
                for label,verdict in (('Internal consistency','Match'),
                                      ('Independent digest','Not supplied'),
                                      ('Source replay','Not run'),
                                      ('Behavioral replay','Not applicable' if renderer==project_page else 'Not run'),
                                      ('Expectation',expectation)):
                    self.assertIn(f'<dt>{label}</dt><dd>{verdict}</dd>',page)
                origin = data['origin']
                root = 'https://github.com/'+origin['repo']
                self.assertIn(f"--publication {origin['repo']}@{origin['run']}.{origin['attempt']}",page)
                self.assertIn(root+'/tree/'+origin['revision'],links)
                self.assertIn(f"{root}/actions/runs/{origin['run']}/attempts/{origin['attempt']}",links)
                for field in ('--expected HASH',data['observed_at'],data['schema'],data['scanner']['version'],
                              data['scanner']['sha256'],data['generator']['sha256'],
                              data['environment']['platform'],data['environment']['python']):
                    self.assertIn(field,page)
                if renderer==project_page:
                    self.assertIn('--registry data/projects',page)
                else:
                    self.assertIn(data['plan_schema'],page)
                    self.assertIn(data['plan_sha256'],page)

    def test_missing_time_and_untrusted_identity_text(self):
        data = example()
        hostile = '</code><script>alert(1)</script>'
        data['environment']['platform'] = hostile
        data['observed_at'] = None
        page = answer_page.render(data).decode()
        self.assertIn('Time unavailable',page)
        self.assertIn(escape(hostile),page)
        self.assertNotIn('script',Links(page).tags)

    def test_static_source_freshness_in_directory_report_and_catalog(self):
        source = self.source
        local = projects.assemble(source['project'],source['snapshot'],source['release'],source['branch'])
        for report in (source,local):
            for nested in (False,True):
                with self.subTest(nested=nested,hosted=bool(report['origin'])):
                    site = project_site.render({'demo':report},nested=nested)
                    entry = decode(site['catalog.json'])['projects']['demo']
                    self.assertEqual(entry['current_freshness'],'unknown')
                    self.assertEqual(entry['snapshot']['checked_at'],report['observed_at'])
                    for path in ('index.html','demo/index.html'):
                        html = site[path].decode()
                        self.assertIn('Last successful source check · <time datetime="'+report['observed_at']+
                                      '">2026-12-29 11:53:29 UTC</time>',html)
                        self.assertIn('Current freshness unknown.',html)
                        self.assertIn('cannot show whether a later refresh failed',html)
                        links = Links(html).links
                        self.assertNotIn('https://github.com/other/demo/actions',links)
                        self.assertEqual('https://github.com/publisher/guide/actions' in links,
                                         bool(report['origin']))

    def test_source_freshness_rejects_invalid_time_or_publisher(self):
        for change in (dict(observed_at='2026-12-30T11:53:29+00:00'),
                       dict(origin=dict(self.source['origin'],repo='owner/"><img>')),
                       dict(snapshot=dict(self.source['snapshot'],checked_at='"><img>'),observed_at='"><img>')):
            with self.subTest(change=change),self.assertRaises(ValueError):
                project_page.freshness(dict(self.source,**change))

    def test_reject_wrong_publisher_or_claimed_local_replay(self):
        for renderer,data in ((project_page,self.source),(behavior_page,fixture()),(answer_page,example())):
            for field,change in (('generator',dict(repo='other/publisher')),
                                 ('verification',dict(source_replay='match')),
                                 ('verification',dict(expectation='error'))):
                altered = deepcopy(data)
                altered[field].update(change)
                with self.subTest(view=renderer.__name__,change=change),self.assertRaises(ValueError):
                    renderer.render(altered)

    def test_answer_links_leave_only_filterable_views_in_the_source_switcher(self):
        answer = dict(id='f'*64,question='Does it work?',project=self.source['project'])
        html = project_page.render(self.source,answers=[answer]).decode()
        self.assertIn('answer-'+answer['id']+'.html',html)
        # project_page.js attaches filters to each section. An extra section breaks all filters.
        self.assertEqual(Links(html).tags.count('section'),html.count('class="filters"'))
