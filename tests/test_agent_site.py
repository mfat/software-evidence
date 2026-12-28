"""The public download, CLI input and eligible release must agree."""
import unittest
from pathlib import Path
from unittest.mock import patch

from portal import agent_protocol, agent_queue, agent_site
from portal.core import encode, sha
from tests.test_agent import fixture


class PublishedRequests(unittest.TestCase):
    def setUp(self):
        self.row, self.sources = fixture()
        self.snapshot = {'sshpilot': {'checked_at': '2026-12-28T04:23:00Z'}}
        self.release = dict(commit=self.row['commit'], queue=[self.row['id']], records=[self.row])
        self.repo = Path('unused')
        reader = patch.object(agent_queue,'source_files',return_value=self.sources)
        reader.start()
        self.addCleanup(reader.stop)
        self.ctx = agent_queue.prepare(self.row,self.repo)

    def add(self, inputs):
        empty = dict(queue=[],records=[],commit='0'*40)
        evidence = dict(projects=dict(sshpilot=dict(release=self.release),flickterm=dict(release=empty)))
        self.files = {'architecture/evidence.json':encode(evidence)}
        return agent_site.add(self.files,{},self.snapshot,inputs)

    def test_download_and_local_checker_match(self):
        item = self.add({'sshpilot':self.ctx})
        self.assertEqual(set(item['requests']),{'sshpilot'})
        ref = item['requests']['sshpilot']
        raw = self.files[ref['path']]
        self.assertEqual(raw,encode(agent_protocol.request(self.ctx)))
        self.assertEqual(ref['sha256'],sha(raw))
        self.assertEqual(sha(self.files[item['page']]),item['sha256'])
        self.assertEqual(agent_site.restore(self.files),{'sshpilot':self.ctx})
        agent_site.verify_git(self.files,'sshpilot',self.repo)
        self.files[ref['path']] = raw.replace(b'plain English',b'wrong text')
        with self.assertRaises(ValueError):
            agent_site.verify_git(self.files,'sshpilot',self.repo)

    def test_missing_and_stale_requests(self):
        with self.assertRaises(ValueError):
            self.add({})
        changed = dict(self.ctx,record=dict(self.ctx['record'],id='0'*64))
        with self.assertRaises(ValueError):
            self.add({'sshpilot':changed})
        self.release['queue'] = []
        self.assertEqual(self.add({})['requests'],{})
        self.assertEqual(agent_site.restore(self.files),{})
