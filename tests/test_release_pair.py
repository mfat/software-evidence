"""Cross-release comparisons must retain the observations and surface changed inputs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import behavior, project_answer, project_scan, projects, release_history, release_pair
from portal.core import encode, sha
from tests.test_behavior_plan import entry
from tests.test_release_history import FIRST, SECOND, LATER, OBSERVED, REASON, AMENDED


def sample(tag, stamp, *, path='reader.py', parser='urlsplit', control='b', guess='b', states='PP'):
    """Archive a generic question with independently variable inputs, source and results."""
    commit = tag[1] * 40
    pin = dict(id='sample', name='Sample', repo='example/sample', tag=tag, commit=commit, roots=[path])
    files = [entry(path, f'from urllib.parse import {parser}\n'
                   f'def part(value):\n    return {parser}(value).path\n')]
    scan = project_scan.scan(pin['id'], commit, files)
    snapshot = dict(branch='HEAD', commit=commit, latest_tag=None, latest_commit=None, checked_at=stamp)
    report = projects.assemble(pin, snapshot, scan, scan, origin=None)
    target = behavior.chosen(pin, files, path + ':part')
    request = behavior.agent.request(pin, target)
    pair = dict(input='a', expect='a', control=control, control_expect=guess)
    reply = dict(request_sha256=sha(encode(request)), pairs=[pair])
    draft = behavior.agent.draft(pin, target, request, reply)
    plan = behavior.discover(pin, files, drafts=[draft], examples_only=True)
    execution = dict(plan_sha256=sha(encode(plan)), states=[states])
    result = behavior.report(plan, execution, None, observed_at=stamp)
    answer, = project_answer.records(result)
    return dict(report=report, plan=plan, result=result, answer=answer)


class ReleasePair(TestCase):
    def setUp(self):
        self.archive = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(behavior, 'execute', side_effect=AssertionError('Executed target')))
        self.append('v1', OBSERVED)

    def append(self, tag, stamp=FIRST, **options):
        return release_history.append(self.archive, sample(tag, stamp, **options), 'Published result.', SECOND)

    def compare(self, target='v2'):
        return release_pair.compare(self.archive, 'v1', target)

    def test_same_cases_new_tag_and_correction_keep_both_observation_dates(self):
        original = self.append('v2')
        corrected = release_history.correct(self.archive, original, AMENDED, REASON, LATER)
        report = self.compare()
        self.assertEqual(report['before']['observed_at'], OBSERVED)
        side = report['after']
        self.assertEqual((side['observed_at'], side['published_at']), (FIRST, LATER))
        self.assertEqual((side['original'], side['latest']), (original, corrected))
        self.assertEqual((side['statement'], side['reason']), (AMENDED, REASON))
        self.assertEqual((report['outcomes'], report['changes'], report['review']), ('same', [], []))
        self.assertEqual(encode(report), encode(self.compare()))

    def test_changed_dependency_opens_review_even_when_the_example_passes(self):
        self.append('v2', parser='urlparse')
        report = self.compare()
        self.assertEqual(report['outcomes'], 'same')
        self.assertEqual(set(report['changes']), {'source_file', 'function_body', 'dependencies'})
        self.assertEqual([r['dependency'] for r in report['review']], report['changes'])
        for item in report['review']:
            self.assertEqual(item['state'], 'open')
            self.assertNotEqual(item['before_sha256'], item['after_sha256'])
        self.assertEqual(report['before']['source']['dependencies'], ['urlsplit'])
        self.assertEqual(report['after']['source']['dependencies'], ['urlparse'])

    def test_runner_and_runtime_change_without_source_change(self):
        programs = behavior.programs()
        programs['portal/behavior_worker.py'] = '0' * 64
        with patch.object(behavior, 'programs', return_value=programs), \
             patch.object(behavior.sandbox, 'IMAGE', 'python@sha256:' + '1' * 64):
            self.append('v2')
        self.assertEqual(set(self.compare()['changes']), {'runner', 'runtime'})

    def test_component_or_control_change_cannot_masquerade_as_the_same_test(self):
        choices = [('component', dict(path='other.py')), ('examples', dict(control='alpha')),
                   ('expectations', dict(guess='alpha'))]
        for index, (key, options) in enumerate(choices, start=2):
            with self.subTest(key=key):
                tag = 'v' + str(index)
                self.append(tag, **options)
                report = self.compare(tag)
                self.assertEqual(report['outcomes'], 'not_comparable')
                self.assertIn(key, report['changes'])

    def test_failure_and_error_are_distinct_from_a_gap(self):
        self.append('v2', states='PF')
        self.append('v3', states='PE')
        self.assertEqual(self.compare()['outcomes'], 'changed')
        self.assertEqual(self.compare()['after']['cases'][1]['outcome'], 'fail')
        self.assertEqual(self.compare('v3')['outcomes'], 'not_comparable')
        self.assertEqual(self.compare('v3')['after']['status'], 'error')
        missing = self.compare('v4')
        self.assertEqual(missing['outcomes'], 'unavailable')
        self.assertEqual(missing['after'], dict(tag='v4', status='unavailable'))

    def test_invalid_selection_and_changed_archive_fail_closed(self):
        for tag in ('v1', '../v1'):
            with self.assertRaises(ValueError):
                self.compare(tag)
        key = self.append('v2')
        path = self.archive / 'entries' / (key + '.json')
        path.write_bytes(path.read_bytes().replace(b'Published result.', b'Another result.'))
        with self.assertRaises(ValueError):
            self.compare()
