"""Verify the static request handoff without running a browser or an agent."""
from base64 import b64encode
from hashlib import sha256
from html.parser import HTMLParser
import json
from unittest import TestCase

from portal import agent_page
from portal.core import encode, sha


def packet(key='sshpilot'):
    return dict(project=key, role='author', tag='v1.2', instructions='Return JSON only.',
                record=dict(id='f'*64, commit='a'*40, symbol='start', function='run',
                            path='src/example file.py', line=4, end=7))


class Document(HTMLParser):
    """Retain only the tags and rendered text needed for the assertions."""

    def __init__(self, raw):
        super().__init__()
        self.nodes = []
        self.content = {}
        self.current = None
        self.feed(raw.decode())
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.nodes.append((tag, attrs))
        if tag in ('style', 'script', 'textarea'):
            self.current = attrs.get('id', tag)
            self.content[self.current] = ''

    def handle_endtag(self, tag):
        if tag in ('style', 'script', 'textarea'):
            self.current = None

    def handle_data(self, data):
        if self.current:
            self.content[self.current] += data

    def tags(self, tag):
        return [attrs for name, attrs in self.nodes if name == tag]


class AgentPage(TestCase):
    def test_digest_prompt_download_and_release_anchor(self):
        packets = {key: packet(key) for key in ('sshpilot', 'flickterm')}
        raw = agent_page.render(packets)
        self.assertEqual(raw, agent_page.render(dict(reversed(list(packets.items())))))
        doc = Document(raw)
        links = {a['href']: a for a in doc.tags('a')}
        for key, data in packets.items():
            prompt = doc.content['prompt-' + key]
            intro, body = prompt.split('\n\n', 1)
            self.assertEqual(body.encode(), encode(data))
            self.assertIn('"request_sha256":"' + sha(encode(data)) + '"', intro)
            self.assertEqual(json.loads(body), data)
            self.assertEqual(links[key + '.json']['download'], key + '.json')
            self.assertIn(f'../architecture/index.html#{key}/release/queue', links)
            self.assertIn(f'../architecture/index.html#{key}/release/' + 'f' * 64, links)
            self.assertIn(f'https://github.com/mfat/{key}/blob/' + 'a'*40 + '/src/example%20file.py#L4-L7', links)
            project = f'--project {key} --git ../{key}'
            self.assertIn(f'portal.agent_bridge import {project} --request {key}.json --response response.json --out proposal.json'.encode(), raw)
            self.assertIn(f'portal.agent_bridge export --role verifier {project} --proposal proposal.json --out verify.json'.encode(), raw)
        self.assertIn(agent_page.GUIDE, links)
        self.assertIn(agent_page.RUNS, links)

    def test_untrusted_packet_text_remains_inert_and_copyable(self):
        data = packet()
        dangerous = '</textarea><script>wrong()</script><img src="other"><a href="bad"> &amp;'
        data['instructions'] = data['record']['symbol'] = data['tag'] = dangerous
        data['record']['path'] = 'src/" s & <file>.py'
        raw = agent_page.render(dict(sshpilot=data, flickterm=None))
        doc = Document(raw)
        self.assertNotIn(dangerous.encode(), raw)
        self.assertEqual(len(doc.tags('script')), 1)
        self.assertEqual(len(doc.tags('textarea')), 1)
        self.assertFalse(doc.tags('img'))
        self.assertFalse(doc.tags('form'))
        self.assertEqual(json.loads(doc.content['prompt-sshpilot'].split('\n\n', 1)[1]), data)
        self.assertNotIn(b'flickterm.json', raw)
        self.assertNotIn(b'--project flickterm', raw)

    def test_policy_and_copy_controls(self):
        raw = agent_page.render(dict(sshpilot=None, flickterm=packet('flickterm')))
        doc = Document(raw)
        policy, = [m['content'] for m in doc.tags('meta') if m.get('http-equiv') == 'Content-Security-Policy']
        self.assertIn("default-src 'none'", policy)
        for tag in ('style', 'script'):
            digest = b64encode(sha256(doc.content[tag].encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", policy)
        self.assertNotIn('unsafe-inline', policy)
        ids = [attrs['id'] for _, attrs in doc.nodes if 'id' in attrs]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(len(doc.tags('button')), 3)
        for b in doc.tags('button'):
            self.assertIn(b['data-copy'], ids)
            self.assertIn('hidden', b)
            self.assertTrue(b['aria-label'])
        self.assertIn('readonly', doc.tags('textarea')[0])
        self.assertIn('navigator.clipboard.writeText', doc.content['script'])
        self.assertNotIn('innerHTML', doc.content['script'])

    def test_empty_queues_still_link_to_evidence(self):
        raw = agent_page.render(dict(sshpilot=None, flickterm=None))
        doc = Document(raw)
        self.assertFalse(doc.tags('button'))
        self.assertFalse(doc.tags('textarea'))
        self.assertNotIn(b'portal.agent_bridge', raw)
        self.assertNotIn(b'.json"', raw)
        for key in ('sshpilot', 'flickterm'):
            self.assertIn(f'#{key}/release/queue'.encode(), raw)
            self.assertIn(f'#{key}/release/evidence'.encode(), raw)

    def test_reject_wrong_project_invalid_path_or_revision(self):
        for bad in (dict(role='verifier'), dict(project='flickterm'),
                    dict(record={**packet()['record'], 'path': '../other'}),
                    dict(record={**packet()['record'], 'commit': 'main'})):
            with self.assertRaises(ValueError):
                agent_page.render(dict(sshpilot={**packet(), **bad}, flickterm=None))
