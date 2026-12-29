"""Offline controls for the two independent builds and the post-deployment pin."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import core
from tools import frozen_build


class FrozenBuild(TestCase):
    def test_direct_requirements_are_preserved_by_the_lock(self):
        locked = [line.split(' --hash=')[0].lower() for line in frozen_build.LOCK.read_text().splitlines()
                  if line and not line.startswith('#')]
        for line in (core.BASE / 'requirements-publish.txt').read_text().splitlines():
            if line and not line.startswith('#'):
                self.assertIn(line.lower(), locked)
        with patch.object(frozen_build, 'version', return_value='0.0.0'):
            with self.assertRaisesRegex(ValueError, 'Wrong installed version'):
                frozen_build.dependencies()

    def test_reject_unpinned_and_duplicate_requirements(self):
        with TemporaryDirectory() as tmp:
            lock = Path(tmp) / 'requirements'
            with patch.object(frozen_build, 'LOCK', lock), patch.object(frozen_build, 'version', return_value='1'):
                for bad in ('pkg>=1', 'pkg==1', 'pkg==1 --hash=sha256:abc',
                            ('pkg==1 --hash=sha256:' + 'a'*64 + '\n') * 2):
                    lock.write_text(bad)
                    with self.assertRaisesRegex(ValueError, 'wheel pin'):
                        frozen_build.dependencies()

    def test_changed_manifest_is_rejected_before_counting_a_replay(self):
        with TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / 'SHA256SUMS').write_bytes(frozen_build.FIXED.read_bytes() + b'\n')
            self.enterContext(patch.object(frozen_build.sys, 'version_info', (3, 12)))
            with patch.object(frozen_build, 'dependencies', return_value=21), \
                 patch.object(core, 'build', return_value=core.sha(frozen_build.FIXED.read_bytes())), \
                 patch.object(core, 'verify') as verify:
                with self.assertRaisesRegex(ValueError, 'Frozen files differ'):
                    frozen_build.rebuild(site)
                verify.assert_not_called()

    def test_separate_runners_compare_before_refresh_and_keep_a_publication_pin(self):
        workflow = (core.BASE / '.github/workflows/pages.yml').read_text()
        first = workflow.split('\n  rebuild:\n')[1].split('\n  probes:\n')[0]
        second = workflow.split('\n  build:\n')[1].split('\n  deploy:\n')[0]
        for job in (first, second):
            self.assertIn('actions/checkout@', job)
            self.assertIn('run: bash tools/rebuild_candidate.sh', job)
            self.assertIn('persist-credentials: false', job)
        self.assertIn('needs: [rebuild,', second)
        self.assertIn('FIRST_RECEIPT: ${{ needs.rebuild.outputs.receipt }}', second)
        self.assertLess(second.index('tools/rebuild_candidate.sh'), second.index('portal refresh'))
        self.assertLess(second.index('sha256sum SHA256SUMS'), second.index('actions/upload-pages-artifact'))
        self.assertIn('EXPECTED: ${{ needs.build.outputs.combined }}', workflow)
        self.assertIn('tools.check_combined --base', workflow)
