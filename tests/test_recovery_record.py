"""Cross-check the retained 3C receipts without downloading a newer publication."""
from pathlib import Path
from unittest import TestCase

from portal.core import encode, read, sha


class RecoveryRecord(TestCase):
    def test_reconstruct_both_pre_upload_manifests_from_published_file_hashes(self):
        proof = read(Path(__file__).resolve().parents[1] / 'evidence/milestone-3c.json')
        first = proof['drill']['report']
        second = proof['repeat_drill_from_public_downloads']
        self.assertEqual(first['origin']['revision'], proof['revision'])
        self.assertTrue(proof['workflow'].endswith('/' + str(first['origin']['run'])))
        self.assertEqual(sha(encode(first)), proof['drill']['sha256'])
        self.assertIsNone(second['origin'])
        self.assertEqual(first['failures'], second['failures'])
        self.assertEqual(set(proof['publications']), {'source', 'behavior'})
        for name, publication in proof['publications'].items():
            receipt = publication['receipt']
            self.assertEqual(sha(encode(receipt)), publication['receipt_sha256'])
            again = dict(receipt, checked_at=publication['additional_download_and_restore_at'])
            self.assertEqual(sha(encode(again)), publication['additional_receipt_sha256'])
            entries = dict(receipt['files'])
            pin = publication['pre_upload_sha256']
            self.assertEqual(pin, entries.pop('SHA256SUMS'))
            self.assertEqual(pin, receipt['manifest_sha256'])
            self.assertNotIn('.nojekyll', entries)
            entries['.nojekyll'] = sha(b'')
            manifest = ''.join(f'{digest}  {path}\n' for path, digest in sorted(entries.items()))
            self.assertEqual(sha(manifest.encode()), pin)
            for attempt in (first, second):
                row = attempt['sites'][name]
                self.assertEqual(row['file_count'], len(receipt['files']))
                self.assertEqual(row['manifest_sha256'], pin)
                self.assertEqual(row['restored_manifest_sha256'], pin)
                self.assertEqual(row['original_sha256'], entries['index.html'])
                self.assertNotEqual(row['altered_sha256'], entries['index.html'])
                self.assertEqual(row['restored_sha256'], entries['index.html'])
