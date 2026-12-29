"""Lock down the small portable workflow without a YAML runtime dependency."""
from pathlib import Path
import re
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT/'examples/repository-pages.yml').read_text(encoding='utf-8')
HEADER, JOBS = WORKFLOW.split('\njobs:\n')
JOBS_BEFORE_LIVE, LIVE = JOBS.split('\n  verify-live:\n')
BUILD, DEPLOY = JOBS_BEFORE_LIVE.split('\n  deploy:\n')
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
        self.assertEqual(re.findall(r'^  ([\w-]+):', JOBS, re.M), ['build', 'deploy', 'verify-live'])
        self.assertIn(f'    if: {GATE} && github.event.deleted != true\n', BUILD)
        self.assertIn(f'    needs: build\n    if: {GATE}\n', DEPLOY)
        self.assertIn('      name: github-pages\n', DEPLOY)
        self.assertNotRegex(WORKFLOW, r'pull_request|workflow_run|continue-on-error|always\(')

    def test_build_and_deploy_have_separate_minimal_permissions(self):
        self.assertIn('\npermissions: {}\n', HEADER)
        self.assertEqual(WORKFLOW.count('permissions:'), 4)
        self.assertEqual(BUILD.split('    permissions:\n')[1].split('    steps:')[0],
                         '      contents: read\n')
        self.assertEqual(DEPLOY.split('    permissions:\n')[1].split('    environment:')[0],
                         '      pages: write\n      id-token: write\n')
        self.assertIn('          persist-credentials: false\n', BUILD)
        self.assertEqual(WORKFLOW.count('github.token'), 1)
        self.assertEqual(WORKFLOW.count('env:'), 2)
        self.assertIn('        env:\n          PORTAL_GITHUB_TOKEN: ${{ github.token }}\n'
                      f'        run: {GENERATE}\n      - name:', BUILD)
        self.assertNotRegex(WORKFLOW, r'secrets\.|write-all|mfat|sshpilot|flickterm|tvhplayer|REPLACE')
        self.assertNotRegex(DEPLOY, r'checkout|run:|env:')

    def test_pinned_actions_and_source_only_replay_before_upload(self):
        actions = re.findall(r'uses: (\S+)', WORKFLOW)
        self.assertEqual([a.split('@')[0] for a in actions],
                         ['actions/checkout', 'actions/upload-pages-artifact', 'actions/deploy-pages',
                          'actions/checkout', 'actions/upload-artifact'])
        for action in actions:
            self.assertRegex(action, r'@[0-9a-f]{40}$')
        self.assertEqual(WORKFLOW.count('    runs-on: ubuntu-24.04\n'), 3)
        self.assertEqual(re.findall(r'run: (.*)', BUILD), [
            r"python3 --version | grep -E '^Python 3\.12\.' && test ! -e public && test ! -L public",
            GENERATE, REPLAY, '|'])
        self.assertLess(BUILD.index(REPLAY), BUILD.index('actions/upload-pages-artifact@'))
        self.assertIn('          path: public\n', BUILD)

    def test_post_deploy_verification_is_read_only_and_pins_all_three_workflows(self):
        for name in ('repository', 'behavior', 'restore'):
            text = (ROOT / 'examples' / (name + '-pages.yml')).read_text()
            before, steps = text.split('      - name: Save the independent manifest digest before upload')
            self.assertEqual(steps, WORKFLOW.split('      - name: Save the independent manifest digest before upload')[1])
            self.assertIn('manifest: ${{ steps.pin.outputs.manifest }}', before)
        self.assertLess(BUILD.index(REPLAY), BUILD.index('sha256sum public/SHA256SUMS'))
        self.assertLess(BUILD.index('sha256sum public/SHA256SUMS'), BUILD.index('actions/upload-pages-artifact@'))
        self.assertIn('url: ${{ steps.deployment.outputs.page_url }}', DEPLOY)
        self.assertIn('needs: [build, deploy]', LIVE)
        self.assertIn(f'    if: {GATE} && github.event.deleted != true', LIVE)
        self.assertIn('    permissions:\n      contents: read\n    steps:', LIVE)
        self.assertNotRegex(LIVE, r'write|token|secrets|continue-on-error|always\(')
        self.assertIn('BASE: ${{ needs.deploy.outputs.url }}', LIVE)
        self.assertIn('EXPECTED: ${{ needs.build.outputs.manifest }}', LIVE)
        self.assertIn('portal.deployed --base "$BASE" --expected "$EXPECTED"', LIVE)
        self.assertIn('--out retained/receipt.json --keep retained/site', LIVE)
        self.assertLess(LIVE.index('portal.deployed'), LIVE.index('actions/upload-artifact@'))
        self.assertIn('name: verified-site-${{ github.run_attempt }}', LIVE)
        self.assertIn('include-hidden-files: true', LIVE)
        self.assertIn('if-no-files-found: error', LIVE)

    def test_restore_uses_explicit_attempt_and_separate_digest(self):
        text = (ROOT / 'examples/restore-pages.yml').read_text()
        header, before = text.split('\njobs:\n')
        build, deploy = before.split('\n  deploy:\n')
        self.assertEqual(re.findall(r'^  (\w+):', header.split('permissions:')[0], re.M), ['workflow_dispatch'])
        self.assertIn('group: pages-${{ github.ref }}', header)
        self.assertIn('    if: ' + GATE, build)
        self.assertNotRegex(build, r'write|--fetch|portal projects|secrets|continue-on-error')
        self.assertIn('name: verified-site-${{ inputs.attempt }}', build)
        self.assertIn('run-id: ${{ inputs.run_id }}', build)
        self.assertIn('EXPECTED: ${{ inputs.manifest_sha256 }}', build)
        self.assertIn('portal.recovery --artifact retained --expected "$EXPECTED" --out public', build)
        self.assertLess(build.index('portal.recovery'), build.index('sha256sum public/SHA256SUMS'))
        for action in re.findall(r'uses: (\S+)', text):
            self.assertRegex(action, r'@[0-9a-f]{40}$')

    def test_reference_run_checks_and_recovers_both_standalone_artifacts(self):
        workflow = (ROOT / '.github/workflows/pages.yml').read_text()
        build, remainder = workflow.split('\n  verify-standalone:\n')
        check, remainder = remainder.split('\n  check-recovery:\n')
        restore = remainder.split('\n  replay-answers:\n')[0]
        self.assertIn('tools.recovery_drill --actions', build)
        self.assertIn('sha256sum "recovery/$mode/SHA256SUMS"', build)
        self.assertIn('recovery/index.html recovery/report.json', build)
        self.assertIn('mode: [source, behavior]', check)
        self.assertIn('needs: [build, deploy, verify-live]', check)
        self.assertIn('EXPECTED: ${{ needs.build.outputs[matrix.mode] }}', check)
        self.assertIn('portal.deployed --base "${BASE%/}/recovery/$MODE/"', check)
        self.assertIn('needs: [build, verify-standalone]', restore)
        self.assertIn('pattern: verified-*-${{ github.run_attempt }}', restore)
        self.assertLess(restore.index('actions/download-artifact@'), restore.index('portal.recovery'))
        self.assertIn('sha256sum --strict --check SHA256SUMS', restore)
        self.assertNotRegex(check + restore, r'write|token|secrets|continue-on-error|always\(')
