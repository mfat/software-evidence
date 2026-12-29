"""Lock down the small portable workflow without a YAML runtime dependency."""
from pathlib import Path
import re
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT/'examples/repository-pages.yml').read_text(encoding='utf-8')
HEADER, JOBS = WORKFLOW.split('\njobs:\n')
BUILD, DEPLOY = JOBS.split('\n  deploy:\n')
GATE = "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
GENERATE = 'python3 -B -m portal projects build --registry data/projects --fetch --out public --actions'
REPLAY = 'python3 -B -m portal projects check --registry data/projects --site public --replay --actions'


class RepositoryPages(TestCase):
    def test_only_default_branch_deploys(self):
        triggers = HEADER.split('\non:\n')[1].split('\n\n')[0]
        self.assertEqual(re.findall(r'^  (\w+):', triggers, re.M),
                         ['push', 'schedule', 'workflow_dispatch'])
        self.assertIn("branches: ['**']", triggers)
        self.assertRegex(triggers, r"cron: '[0-9]+ [0-9]+ \* \* \*'")
        self.assertEqual(re.findall(r'^  ([\w-]+):', JOBS, re.M), ['build', 'deploy'])
        self.assertIn(f'    if: {GATE} && github.event.deleted != true\n', BUILD)
        self.assertIn(f'    needs: build\n    if: {GATE}\n', DEPLOY)
        self.assertIn('      name: github-pages\n', DEPLOY)
        self.assertNotRegex(WORKFLOW, r'pull_request|workflow_run|continue-on-error|always\(')

    def test_build_and_deploy_have_separate_minimal_permissions(self):
        self.assertIn('\npermissions: {}\n', HEADER)
        self.assertEqual(WORKFLOW.count('permissions:'), 3)
        self.assertEqual(BUILD.split('    permissions:\n')[1].split('    steps:')[0],
                         '      contents: read\n')
        self.assertEqual(DEPLOY.split('    permissions:\n')[1].split('    environment:')[0],
                         '      pages: write\n      id-token: write\n')
        self.assertIn('          persist-credentials: false\n', BUILD)
        self.assertEqual(WORKFLOW.count('github.token'), 1)
        self.assertEqual(WORKFLOW.count('env:'), 1)
        self.assertIn('        env:\n          PORTAL_GITHUB_TOKEN: ${{ github.token }}\n'
                      f'        run: {GENERATE}\n      - name:', BUILD)
        self.assertNotRegex(WORKFLOW, r'secrets\.|write-all|mfat|sshpilot|flickterm|tvhplayer|REPLACE')
        self.assertNotRegex(DEPLOY, r'checkout|run:|env:')

    def test_pinned_actions_and_source_only_replay_before_upload(self):
        actions = re.findall(r'uses: (\S+)', WORKFLOW)
        self.assertEqual([a.split('@')[0] for a in actions],
                         ['actions/checkout', 'actions/upload-pages-artifact', 'actions/deploy-pages'])
        for action in actions:
            self.assertRegex(action, r'@[0-9a-f]{40}$')
        self.assertEqual(WORKFLOW.count('    runs-on: ubuntu-24.04\n'), 2)
        self.assertEqual(re.findall(r'run: (.*)', BUILD), [
            r"python3 --version | grep -E '^Python 3\.12\.' && test ! -e public && test ! -L public",
            GENERATE, REPLAY])
        self.assertLess(BUILD.index(REPLAY), BUILD.index('actions/upload-pages-artifact@'))
        self.assertIn('          path: public\n', BUILD)
