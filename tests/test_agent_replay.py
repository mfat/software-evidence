"""An advisory opinion cannot replace a measured result or authorize publication."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import agent, agent_model, agent_protocol as protocol, agent_queue, agent_verifier
from portal.core import BASE, encode, sha
from tests.test_agent import DRAFT, ENV, fixture


class ReviewReplay(TestCase):
    def test_only_known_passing_results_supply_observations(self):
        for name, expected in [
                ('website.c','zero launches'),('registry.py','timeout'),
                ('terminal.py','Ghostty'),
                ('tools.py','sshpass'),
                ('catalog.c','HTTPS'),
                ('hotkey.c','shortcut'),
        ]:
            path = 'probes/agent_'+name
            check = dict(outcome='pass',drivers={path:sha((BASE/path).read_bytes())})
            proposal = dict(reviewed_behavior=check,draft=dict(open='What happens on Close?'))
            details = protocol.observations(proposal)
            self.assertIn(expected, ' '.join(details['observed']))
            self.assertEqual(bool(details['possible_overlap']),name=='website.c')
            for outcome in ('not_run','error','fail'):
                check['outcome'] = outcome
                self.assertEqual(protocol.observations(proposal),dict(observed=[],possible_overlap=[]))
            check.update(outcome='pass',drivers={path:'0'*64})
            self.assertFalse(protocol.observations(proposal)['observed'])

    def test_replay_both_reports_without_inference(self):
        row, files = fixture()
        with TemporaryDirectory() as home, patch.object(agent_queue,'source_files',return_value=files), \
                patch.object(agent_model,'complete',side_effect=AssertionError('Inference in replay')), \
                patch.object(agent_queue,'live_queue',side_effect=AssertionError('Network in replay')):
            repo = Path(home)
            context = agent_queue.prepare(row,repo)
            run = agent.origin(ENV)
            author = agent.build(context,repo,DRAFT,agent_model.DEFAULT,640,run,date(2026,12,28),'a'*64)
            request = protocol.request(context,author,repo)
            review = dict(judgment='consistent',support=2,reason='The recipient matches the excerpt.',
                          limitation='No response is tested.',follow_up='What can the caller supply?')
            saved = agent_verifier.evaluation(context,request,review,640,run)
            proposal, report = repo/'author.json',repo/'review.json'
            proposal.write_bytes(encode(author))
            report.write_bytes(encode(saved))
            args = ['replay','--proposal',str(proposal),'--review',str(report),'--git',str(repo)]
            with redirect_stdout(StringIO()):
                self.assertEqual(agent_verifier.replay_cli(args),0)
            for edit in (dict(publication='approved'),dict(proposal_sha256='a'*64),
                         dict(workflow=dict(run,attempt=2)),dict(replay_details={'observed':['passed']})):
                report.write_bytes(encode(dict(saved,**edit)))
                with self.assertRaises(ValueError):
                    agent_verifier.replay_cli(args)
