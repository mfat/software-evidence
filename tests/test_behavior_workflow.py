"""Protect the opt-in Pages workflow and its two independent result channels."""
from pathlib import Path
import re
from unittest import TestCase

EXAMPLES=Path(__file__).resolve().parents[1]/'examples'
WORKFLOW=(EXAMPLES/'behavior-pages.yml').read_text(encoding='utf-8')
BASE=(EXAMPLES/'repository-pages.yml').read_text(encoding='utf-8')
HEADER,BODY=WORKFLOW.split('\njobs:\n')
JOBS=dict(re.findall(r'^  ([a-z-]+):\n(.*?)(?=^  [a-z-]+:\n|\Z)',BODY,re.M|re.S))
GATE="github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"


class BehaviorPages(TestCase):
    def test_only_default_branch_can_run_reviewed_plans(self):
        self.assertEqual(HEADER.split('\n',1)[1],BASE.split('\n',1)[1].split('\njobs:\n')[0])
        self.assertIn('\npermissions: {}\n',HEADER)
        self.assertEqual(list(JOBS),['behavior','behavior-replay','build','deploy','verify-live'])
        self.assertNotRegex(WORKFLOW,r'pull_request|workflow_run|continue-on-error|always\(|secrets\.|write-all')
        self.assertEqual(WORKFLOW.count('permissions:'),6)
        for job,body in JOBS.items():
            self.assertIn(f'    if: {GATE}',body)
            self.assertIn('    runs-on: ubuntu-24.04\n',body)
            if job!='deploy':
                self.assertIn(' && github.event.deleted != true\n',body)
                self.assertIn('    permissions:\n      contents: read\n    ',body)
                self.assertIn('          persist-credentials: false\n',body)
        self.assertNotIn('behavior',BASE)

    def test_read_only_workers_publish_only_their_own_output(self):
        for name,field in [('behavior','receipt'),('behavior-replay','digest')]:
            body=JOBS[name]
            self.assertEqual(body.split('    outputs:\n')[1].split('    steps:')[0],
                             '      '+field+': ${{ steps.check.outputs.'+field+' }}\n')
            self.assertEqual(re.findall(r'run: (.*)',body),['python3 -B -m portal behavior actions'])
            self.assertIn('        id: check\n',body)
            self.assertNotRegex(body,r'needs:|env:|token|environment:|upload|download|write|secrets')
            self.assertEqual(re.findall(r'uses: (\S+)',body),re.findall(r'uses: (\S+)',BASE)[:1])

    def test_build_and_verification_require_agreement_before_upload(self):
        build=JOBS['build']
        self.assertIn('    needs: [behavior, behavior-replay]\n    env:\n'
                      '      BEHAVIOR_TESTS: ${{ needs.behavior.outputs.receipt }}\n'
                      '      BEHAVIOR_REPLAY: ${{ needs.behavior-replay.outputs.digest }}\n',build)
        commands=re.findall(r'run: (.*)',build)
        self.assertEqual(commands[1:],[
            'python3 -B -m portal projects build --registry data/projects --fetch --out public --with-behavior',
            'python3 -B -m portal projects check --registry data/projects --site public --replay --with-behavior', '|'])
        self.assertIn('        env:\n          PORTAL_GITHUB_TOKEN: ${{ github.token }}\n'
                      '        run: '+commands[1]+'\n',build)
        self.assertEqual(WORKFLOW.count('github.token'),1)
        self.assertLess(build.index(commands[2]),build.index('actions/upload-pages-artifact@'))
        self.assertIn('          path: public\n',build)
        self.assertEqual(WORKFLOW.split('\n  deploy:\n')[1],BASE.split('\n  deploy:\n')[1])
        self.assertEqual(re.findall(r'uses: (\S+)',build+JOBS['deploy']+JOBS['verify-live']),re.findall(r'uses: (\S+)',BASE))
