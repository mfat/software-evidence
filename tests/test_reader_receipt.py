"""Check dated 4C agreements independently of the current renderer."""
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase


EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'


def digest(raw):
    return sha256(raw).hexdigest()


def record_hash(value):
    return digest((json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode())


class ReaderReceipt(TestCase):
    def setUp(self):
        self.proof = json.loads((EVIDENCE / 'milestone-4c.json').read_bytes())
        self.browser = self.proof['browser']
        self.pub = self.proof['publication']

    def test_keyboard_matrix_and_retained_manifest(self):
        files = {**self.pub['files'], '.nojekyll': digest(b'')}
        pin = files.pop('SHA256SUMS')
        self.assertEqual(pin, self.pub['manifest_sha256'])
        self.assertEqual(pin, self.browser['manifest_sha256'])
        self.assertEqual(pin, digest(''.join(f'{d}  {n}\n' for n, d in sorted(files.items())).encode()))
        self.assertEqual(self.proof['privacy']['files_screened'], len(self.pub['files']))
        self.assertEqual(self.browser['links'], dict(answer=0, gap=0, history=1, replay=1, source=1, tests=1))
        runs = self.browser['runs']
        self.assertCountEqual([(row['width'], row['javascript']) for row in runs],
                              [(w, js) for w in (360, 1280) for js in (False, True)])
        for row in runs:
            self.assertEqual(len(row['tabs']), 3)
            for question, tabs in enumerate(row['tabs']):
                self.assertEqual(set(tabs), {'directory', 'history', 'replay', 'source'} |
                                 ({'tests'} if question == 1 else set()))
                self.assertTrue(all(type(count) is int and 0 < count <= 64 for count in tabs.values()))

    def test_agent_browser_and_workflow_agree(self):
        agent_raw = (EVIDENCE / '4c/agent.json').read_bytes()
        self.assertEqual(digest(agent_raw), self.proof['agent_sha256'])
        agent = json.loads(agent_raw)
        self.assertEqual(agent['manifest_sha256'], self.pub['manifest_sha256'])
        self.assertEqual(agent['origin'], self.proof['origin'])
        self.assertEqual(agent['retries'], 0)
        self.assertEqual(agent['attempts'], {'pip': 1, 'redis': 1})
        files = self.pub['files']
        self.assertEqual(digest((EVIDENCE / '4c/behavior.json').read_bytes()), files['pip/behavior.json'])
        selected = json.loads((EVIDENCE / '4a/selection.json').read_bytes())['projects']
        rows = self.proof['workflow_replays']
        self.assertEqual([r['project'] for r in rows], ['pip', 'redis'])
        order = []
        for pin, replay in zip(selected, rows, strict=True):
            key = replay['project']
            view = agent['projects'][key]
            self.assertEqual(view['project'], pin)
            self.assertEqual(pin['commit'], replay['release'])
            self.assertEqual(self.proof['snapshots'][key]['commit'], replay['branch'])
            self.assertEqual(replay['origin'], agent['origin'])
            self.assertEqual(replay['manifest_sha256'], agent['manifest_sha256'])
            self.assertEqual(replay['report_sha256'], files[key + '/report.json'])
            self.assertIn(key + '/history.html', files)
            self.assertIn(key + '/question-' + replay['call_id'] + '.html', files)
            cli = view['cli']
            self.assertEqual(cli['sha256'], replay['report_sha256'])
            self.assertEqual(cli['verification'], replay['observation_checks'])
            self.assertEqual(cli['verification']['source_replay'], 'match')
            self.assertTrue(all(cli[k] == 'match' for k in ('git', 'registry', 'publication_check')))
            self.assertEqual(replay['call_id'], view['source']['id'])
            self.assertEqual(replay['call_sha256'], record_hash(view['source']))
            order.append(replay['call_sha256'])
            self.assertFalse(view['runtime_scope']['source_scan_executed_target'])
            self.assertFalse(view['runtime_scope']['c_executed'])
            self.assertEqual(len(view['answers']), 1 if key == 'pip' else 0)
            for answer in view['answers']:
                self.assertEqual(replay['answer_id'], answer['id'])
                self.assertEqual(answer['sha256'], files[key + '/answer-' + answer['id'] + '.json'])
                self.assertEqual(answer['sha256'], replay['answer_sha256'])
                self.assertEqual(answer['status'], replay['answer_checks']['expectation'])
                self.assertEqual([c['control'] for c in answer['cases']], [False, True])
                order.append(answer['sha256'])
        self.assertEqual(order, self.browser['questions'])
