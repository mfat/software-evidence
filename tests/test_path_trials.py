"""Check the scorer separately from the scanner, without relying on checkout history."""
from copy import deepcopy
from operator import setitem
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal.core import encode
from tests.test_python_paths import FROZEN, ROOT
from tools import path_trials as trials


class PathTrials(TestCase):
    @classmethod
    def setUpClass(cls):
        # Supply only the selected Git blobs to each reader, even in an exported source tree.
        cls.blobs = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in ROOT.rglob('*') if p.is_file()}

        def inventory(directory, commit, roots, include):
            assert commit == trials.COMMIT
            for name, raw in cls.blobs.items():
                path = trials.ROOT + '/' + name
                if any(path == r or path.startswith(r + '/') for r in roots) and include(path):
                    yield path, '0' * 40, raw, ''

        git = patch.object(trials.inventory_git, 'selected_files', inventory)
        git.start()
        cls.addClassCleanup(git.stop)
        cls.scans = [trials.scan(ROOT, order) for order in trials.ORDERS]

    def replay(self, *observations):
        raw = [encode(scan) for scan in observations or self.scans]
        with patch.object(trials, '_worker', side_effect=raw):
            return trials.exercise(ROOT)

    def test_clean_scans_reverse_order_and_match_every_anchor(self):
        first, second = self.scans
        self.assertEqual(list(first), list(reversed(second)))
        result = self.replay()
        self.assertEqual(result['counts'], dict(reaches=4, does_not_reach=4, unresolved=4))
        self.assertEqual(result['fixture_sha256'], FROZEN)
        self.assertEqual(result['cases'], first)
        self.assertEqual(len(result['scan_sha256']), 2)
        self.assertEqual(len(set(result['scan_sha256'].values())), 1)

    def test_worker_can_scan_without_the_key_or_guide(self):
        with patch.dict(self.blobs):
            del self.blobs['expected.json'], self.blobs['README.md']
            self.assertEqual(trials.scan(ROOT, 'forward'), self.scans[0])

    def test_disagreement_stops_before_opening_the_key(self):
        with patch.object(trials.inventory_git, 'selected_files', side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, 'disagree'):
                self.replay(self.scans[0], {})

    def test_agreement_alone_cannot_pass(self):
        for change in (
            lambda r: r.pop('01'),
            lambda r: setitem(r['01']['answer']['path'][1], 3, 1),
            lambda r: r['02']['answer'].update(path=r['01']['answer']['path']),
            lambda r: r['03']['answer'].update(boundary=None),
            lambda r: setitem(r['04']['links']['path'], 2, 'https://example.invalid/'),
            lambda r: r['05'].update(limits=''),
            lambda r: r['06'].update(tracer_sha256='f' * 64),
            lambda r: r['07']['files'].pop('ui/preview.py'),
            lambda r: r['11']['query'].update(argument=1),
            lambda r: r['12'].update(commit='a' * 40),
        ):
            pair = deepcopy(self.scans[0])
            change(pair)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.replay(pair, pair)

    def test_modified_key_or_decoy_cannot_be_scored(self):
        for name in ('expected.json', '08/ui/preview.py'):
            with patch.dict(self.blobs, {name: self.blobs[name] + b'\n'}), self.assertRaises(ValueError):
                self.replay()

    def test_compare_saved_bytes_without_overwriting_evidence(self):
        with TemporaryDirectory() as tmp, patch.object(trials, 'exercise', return_value=self.replay()):
            report = Path(tmp) / 'report.json'
            with patch('builtins.print'):
                trials.main(['--out', str(report)])
                trials.main(['--check', str(report)])
                with self.assertRaises(FileExistsError):
                    trials.main(['--out', str(report)])
                report.write_bytes(report.read_bytes() + b'\n')
                with self.assertRaises(ValueError):
                    trials.main(['--check', str(report)])
