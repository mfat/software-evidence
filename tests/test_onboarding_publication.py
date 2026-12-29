"""Offline integrity checks for the 4B checkpoint, independent of the current scanner."""
import hashlib
import json
from pathlib import Path
from unittest import TestCase


ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / 'evidence/milestone-4b.json'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(record):
    return sha((json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(',', ':')) + '\n').encode())


class PublicationCheckpoint(TestCase):
    def setUp(self):
        self.doc = json.loads(PROOF.read_bytes())
        self.public = self.doc['publication']
        self.files = self.public['files']

    def test_manifest_and_frozen_sources(self):
        saved = {**self.files, '.nojekyll': sha(b'')}
        manifest = saved.pop('SHA256SUMS')
        self.assertEqual(sha(''.join(f'{d}  {p}\n' for p, d in sorted(saved.items())).encode()), manifest)
        self.assertEqual(manifest, self.public['manifest_sha256'])
        selection = (ROOT / 'evidence/4a/selection.json').read_bytes()
        self.assertEqual(sha(selection), self.doc['selection_sha256'])
        self.assertEqual(set(self.doc['projects']), {'pip', 'redis'})
        self.assertEqual({path.split('/')[0] for path in saved},
                         {'.nojekyll', 'index.html', 'catalog.json', 'pip', 'redis'})
        for pin in json.loads(selection)['projects']:
            key = pin['id']
            row = self.doc['projects'][key]
            replay = row['replay']
            self.assertEqual(pin, row['registration'])
            self.assertEqual(pin['commit'], replay['release'])
            self.assertEqual(row['snapshot']['commit'], replay['branch'])
            self.assertEqual(self.doc['origin'], replay['origin'])
            self.assertEqual(manifest, replay['manifest_sha256'])
            self.assertEqual(self.files[key + '/report.json'], replay['report_sha256'])
            self.assertEqual(row['observation']['id'], replay['call_id'])
            self.assertEqual(digest(row['observation']), replay['call_sha256'])
            self.assertEqual(row['observation']['observation']['id'], replay['rule'])
            self.assertEqual(row['declaration'], 'not_issued')
            self.assertFalse(row['runtime_scope']['source_scan_executed_target'])
            self.assertEqual(replay['source_runtime'], 'not_run')
            for test in ('report_checks', 'observation_checks'):
                self.assertEqual(replay[test], dict(internal_consistency='match', independent_digest='match',
                                                    source_replay='match', behavioral_replay='not_applicable',
                                                    expectation='not_applicable'))
            counts = row['release_counts']
            self.assertEqual(counts['matched'], sum(row['release_matches'].values()))
            self.assertEqual(counts['matched'] + counts['unresolved'], counts['calls'])

    def test_worker_digests_control_and_runtime_limits(self):
        native = self.doc['projects']['redis']
        self.assertEqual(native['runtime_scope'], dict(release_languages=['c'], c_compiled=False,
                         c_executed=False, source_scan_executed_target=False, python_functions_selected=0))
        self.assertNotIn('redis/behavior.json', self.files)
        self.assertEqual(native['replay']['rule'], 'c.fopen.read')
        raw = (ROOT / 'evidence/4b/behavior.json').read_bytes()
        saved = json.loads(raw)
        replay = self.doc['projects']['pip']['replay']
        self.assertEqual(sha(raw), self.files['pip/behavior.json'])
        self.assertEqual(sha(raw), replay['behavior_sha256'])
        self.assertEqual(saved['plan_sha256'], replay['plan_sha256'])
        self.assertEqual(self.files['pip/answer-' + replay['answer_id'] + '.json'], replay['answer_sha256'])
        self.assertEqual(saved['origin'], self.doc['origin'])
        self.assertEqual(saved['counts'], {'functions': 1, 'cases': 2, 'controls': 1, 'error': 0, 'fail': 0, 'pass': 2})
        target, = saved['results']
        self.assertEqual(target['function'], '_is_url')
        self.assertEqual([(json.loads(c['input']), c['control'], c['expected'], c['outcome'])
                          for c in target['cases']], [('https://example.invalid', False, 'true', 'pass'),
                                                      ('example.invalid', True, 'false', 'pass')])
        for test in ('behavior_checks', 'answer_checks'):
            self.assertEqual(replay[test], dict(internal_consistency='match', independent_digest='match',
                                                source_replay='match', behavioral_replay='match',
                                                expectation='supported'))
        receipt = dict(schema='software-evidence/behavior-run/2', origin=saved['origin'],
                       generator_sha256=saved['generator']['sha256'],
                       projects={'pip': dict(plan_sha256=saved['plan_sha256'], states=['PP'])})
        self.assertEqual(self.doc['worker_receipts'], {'forward': digest(receipt), 'reverse': digest(receipt)})
