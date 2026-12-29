"""Portable questions, machine requests and release history must describe the same evidence."""
from html import escape
from urllib.parse import quote

from portal import core, onboarding, project_site
from tests.test_behavior_page import _Links
from tests.test_replay_onboarding import TrialRecords


class ReaderPages(TrialRecords):
    def setUp(self):
        super().setUp()
        self.site = project_site.render(self.reports, tests=self.results, collection=onboarding.NAME,
                                        observations=self.selected)

    def test_source_gap_and_agent_packet_match_the_selected_release(self):
        for key, ident in self.selected.items():
            prefix = key + '/'
            call, = [c for c in self.reports[key]['release']['calls'] if c['id'] == ident]
            self.assertEqual(core.decode(self.site[prefix + 'agent.json'])['record'], call)
            pin = self.pins[key]
            source = (f"https://github.com/{pin['repo']}/blob/{pin['commit']}/"
                      f"{quote(call['path'])}#L{call['line']}")
            name = f'question-{ident}.html'
            html = self.site[prefix + name].decode()
            page = _Links(html)
            self.assertNotIn('script', page.tags)
            self.assertIn(prefix + name, _Links(self.site['index.html'].decode()).links)
            for link in (source, '#verify', 'history.html', 'report.json', 'agent.json', 'index.html#' + ident):
                self.assertIn(link, page.links)
            self.assertIn('gap', page.ids)
            self.assertIn('verify', page.ids)
            for field in ('claim', 'method', 'limit'):
                self.assertIn(escape(call['observation'][field]), html)
            self.assertIn('No runtime test for this call', html)
            self.assertIn('--registry data/onboarding/projects --id ' + ident, html)
            self.assertNotIn('verify-answer', html)
            self.assertRegex(self.site[prefix + 'index.html'].decode(), f'id="{ident}"[^>]+ open>')
            self.assertNotIn('behavior.html', page.links)

    def test_history_stays_bound_to_the_current_project_and_test(self):
        for key, pin in self.pins.items():
            history = self.site[key + '/history.html'].decode()
            self.assertIn(pin['commit'], history)
            self.assertIn(pin['tag'], history)
            self.assertNotIn('Earlier publication of this tag', history)
            questions = [link for link in _Links(history).links if link.startswith(('answer-', 'question-'))]
            self.assertEqual(len(questions), 2 if key == 'reader' else 1)
            for name in questions:
                page = _Links(self.site[key + '/' + name].decode())
                self.assertIn('history.html', page.links)
                self.assertIn('#verify', page.links)
                if name.startswith('answer-'):
                    self.assertTrue(any(link.startswith('behavior.html#fn-') for link in page.links))
        proof = core.read(core.BASE / 'evidence/milestone-4b.json')
        for record in proof['projects'].values():
            p, call = record['registration'], record['observation']
            self.assertTrue(onboarding.checkpoint('onboarding', p, call, []))
            self.assertIsNone(onboarding.checkpoint('onboarding', dict(p, commit='f'*40), call, []))
            self.assertIsNone(onboarding.checkpoint('onboarding', p, dict(call, line=0), []))
            self.assertIsNone(onboarding.checkpoint('onboarding', p, call, [{'id': '0'*64}]))
            self.assertIsNone(onboarding.checkpoint('other', p, call, []))

    def test_page_changes_cannot_hide_behind_a_recalculated_manifest(self):
        for path in ('native/history.html', 'reader/agent.json',
                     'native/question-' + self.selected['native'] + '.html'):
            changed = dict(self.site)
            changed[path] += b' '
            changed['SHA256SUMS'] = core.inventory(changed)
            with self.assertRaises(ValueError):
                onboarding.publish({}, changed)
