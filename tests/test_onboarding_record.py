"""Check the saved 4A receipts offline. These are historical measurements, not live reports."""
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[1]
SELECTION = ROOT / 'evidence/4a/selection.json'
RESULT = ROOT / 'evidence/milestone-4a.json'


def digest(raw):
    return sha256(raw).hexdigest()


class OnboardingRecord(TestCase):
    def setUp(self):
        self.selection = json.loads(SELECTION.read_bytes())
        self.proof = json.loads(RESULT.read_bytes())

    def test_two_clean_source_only_stages_bound_to_the_same_preselection(self):
        pins = self.selection['projects']
        self.assertEqual({p['id'] for p in pins}, {'pip', 'redis'})
        self.assertEqual(set(self.proof['trials']), {'online', 'offline'})
        for mode, trial in self.proof['trials'].items():
            receipt = trial['receipt']
            raw = json.dumps(receipt, sort_keys=True, separators=(',', ':')) + '\n'
            self.assertEqual(digest(raw.encode()), trial['sha256'])
            self.assertEqual(receipt['mode'], mode)
            self.assertEqual(receipt['selection_sha256'], digest(SELECTION.read_bytes()))
            self.assertEqual(receipt['revision'], self.selection['generator']['revision'])
            self.assertIs(receipt['checkout_clean_after'], True)
            self.assertEqual(receipt['site_check'], 'match')
            self.assertEqual(receipt['git_replay'], 'match' if mode == 'online' else 'not_run')
            self.assertEqual(set(receipt['projects']), {p['id'] for p in pins})
            expected = {'.nojekyll', 'catalog.json', 'index.html', 'SHA256SUMS'}
            for pin in pins:
                key = pin['id']
                row = receipt['projects'][key]
                self.assertEqual(row['registration_sha256'], digest((json.dumps(pin, indent=2) + '\n').encode()))
                self.assertEqual(row['release']['commit'], pin['commit'])
                self.assertEqual(row['branch']['commit'], row['snapshot']['commit'])
                self.assertEqual((row['runtime'], row['declaration']), ('not_run', 'not_issued'))
                expected.update(f'{key}/{f}' for f in ('report.json', 'agent.json', 'index.html'))
            files = receipt['files']
            self.assertEqual(set(files), expected)
            manifest = ''.join(f'{files[f]}  {f}\n' for f in sorted(files) if f != 'SHA256SUMS')
            self.assertEqual(digest(manifest.encode()), files['SHA256SUMS'])

    def test_all_four_inventories_match_including_unresolved_calls(self):
        online = self.proof['trials']['online']['receipt']['projects']
        offline = self.proof['trials']['offline']['receipt']['projects']
        for key, row in online.items():
            for field in ('generator_sha256', 'scanner', 'registration_sha256', 'release', 'branch'):
                self.assertEqual(row[field], offline[key][field])
            for side in ('release', 'branch'):
                stats = row[side]['counts']
                git = self.proof['local_git_tree_checks'][key][side]
                self.assertEqual(git['blob_hashes_matched'], stats['files'])
                self.assertEqual(sum(git['by_extension'].values()), stats['files'])
                self.assertEqual(stats['files'], stats['read'] + stats['skipped'])
                self.assertEqual(stats['calls'], stats['matched'] + stats['unresolved'])
                self.assertEqual(stats['skipped'], sum(row[side]['skipped'].values()))
        self.assertEqual(online['redis']['release']['counts']['matched'], 0)
        self.assertEqual(online['redis']['release']['counts']['unresolved'], 606)
