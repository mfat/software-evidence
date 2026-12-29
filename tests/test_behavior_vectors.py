"""Closed-input tests with synthetic functions only."""
import json
from unittest import TestCase
from unittest.mock import Mock
from urllib.parse import urlsplit

from portal import behavior_vectors as vectors


def pair(value, expected, control, control_expected):
    return dict(input=value, expect=expected, control=control, control_expect=control_expected)


class BehaviorVectors(TestCase):
    def test_vocabulary_has_unique_ids_values_and_output_only_booleans(self):
        values = vectors.vocabulary()
        self.assertEqual(len(values), len(set(values.values())))
        self.assertIs(values.pop('true'), True)
        self.assertIs(values.pop('false'), False)
        for key, value in values.items():
            self.assertRegex(key, '^[a-z0-9-]+$')
            self.assertIs(type(value), str)
            self.assertLess(len(value), 100)
        values['empty'] = 'tampered'
        self.assertEqual(vectors.vocabulary()['empty'], '')

    def test_public_cases_show_exact_types_and_are_independent(self):
        pairs = [pair('empty', 'false', 'tab', 'true'),
                 pair('padded-true', 'true', 'space', 'false')]
        rows = vectors.cases(pairs)
        self.assertEqual(rows, [
            dict(id='pair-1', input='""', expected='false', control=False),
            dict(id='pair-1-control', input=r'"\t"', expected='true', control=True),
            dict(id='pair-2', input='" TrUe "', expected='true', control=False),
            dict(id='pair-2-control', input='" "', expected='false', control=True),
        ])
        rows[0]['id'] = 'tampered'
        self.assertEqual(vectors.cases(pairs)[0]['id'], 'pair-1')
        text = vectors.cases([pair('upper-true', 'text-true', 'upper-false', 'text-false')])
        self.assertEqual(text[0]['expected'], '"true"')
        self.assertEqual(text[1]['expected'], '"false"')

    def test_no_extra_data_mixed_types_or_repeated_inputs(self):
        good = pair('one', 'true', 'zero', 'false')
        valid = [good, pair('yes', 'true', 'no', 'false')]
        class Name(str):
            pass
        invalid = [
            [], None, True, good, (good,), [None], ['one'], [list(good)],
            [dict(good, code='extra')], [dict(good, expect='false')],
            [dict(good, input='true')], [dict(good, control='false')],
            [dict(good, expect='text-true')], [dict(good, control_expect='text-false')],
            [dict(good, input='zero')], [good, good],
            [good, pair('yes', 'true', 'one', 'false')],
            [good, pair('zero', 'true', 'no', 'false')],
            [good, pair('yes', 'text-true', 'no', 'text-false')],
            [good, pair('yes', 'true', 'no', 'true')],
            [dict(good, input=Name('one'))],
            [{Name(k): v for k, v in good.items()}],
        ]
        for key in good:
            invalid.append([{k: v for k, v in good.items() if k != key}])
            for value in (0, False, None, {}, [], 'YES', 'one\n', 'free text', 'one' * 900):
                invalid.append([dict(good, **{key:value})])
        target = Mock()
        for i, pairs in enumerate(invalid):
            with self.subTest(index=i):
                with self.assertRaises(ValueError):
                    vectors.cases(pairs)
                self.assertEqual(vectors.run(pairs, target, 'pair-1'), 'error')
        for ident in ('unlisted', 'pair-3', True, Name('pair-1'), []):
            self.assertEqual(vectors.run(valid, target, ident), 'error')
        target.assert_not_called()

    def test_eight_pair_limit(self):
        values = [key for key, value in vectors.vocabulary().items() if type(value) is str]
        pairs = [pair(key, 'true', other, 'false') for key, other in zip(values[:9], values[9:18])]
        rows = vectors.cases(pairs[:8])
        self.assertEqual(len(rows), 16)
        self.assertEqual(rows[-1]['id'], 'pair-8-control')
        with self.assertRaises(ValueError):
            vectors.cases(pairs)

    def test_control_rejects_constant_and_output_types_are_exact(self):
        pairs = [pair('one', 'true', 'zero', 'false'), pair('padded-yes', 'true', 'no', 'false')]
        def flag(text):
            return text.strip().lower() in ('1', 'yes')
        for row in vectors.cases(pairs):
            self.assertEqual(vectors.run(pairs, flag, row['id']), 'pass')
            self.assertEqual(vectors.run(pairs, lambda _: True, row['id']),
                             'fail' if row['control'] else 'pass')
            self.assertEqual(vectors.run(pairs, lambda s: int(flag(s)), row['id']), 'fail')
            self.assertEqual(vectors.run(pairs, lambda s: str(flag(s)).lower(), row['id']), 'fail')
        class Answer(str):
            pass
        identity = [pair('a', 'a', 'b', 'b')]
        self.assertEqual(vectors.run(identity, Answer, 'pair-1'), 'fail')

    def test_comparison_uses_the_published_input_and_never_returns_raw_output(self):
        pairs = [pair('https-userinfo', 'path-live', 'rtsp-feed', 'path-feed'),
                 pair('https-encoded', 'path-encoded', 'fragment-only', 'empty')]
        for row in reversed(vectors.cases(pairs)):
            target = Mock(side_effect=lambda text: urlsplit(text).path)
            self.assertEqual(vectors.run(pairs, target, row['id']), 'pass')
            target.assert_called_once_with(json.loads(row['input']))
            self.assertEqual(vectors.run(pairs, lambda _: 'unpublished', row['id']), 'fail')
        broken = Mock(side_effect=RuntimeError('unpublished'))
        self.assertEqual(vectors.run(pairs, broken, 'pair-1-control'), 'error')
        broken.assert_called_once_with(vectors.vocabulary()['rtsp-feed'])
