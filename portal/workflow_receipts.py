"""Validate supplied component observations. This cannot attest an external runner."""

import re

from .core import DIGEST, encode, require, sha

TEST = 'upload-arrow-component-v1'
MUTATION = 'disconnect-original-clicked-before-pointer'
EXPECTED = {
    'success': ['pointer', 'handler', 'batch', 'completed', 'click-delivered'],
    'denied': ['pointer', 'handler', 'batch', 'rejected', 'click-delivered'],
    'disconnected': ['pointer', 'click-delivered'],
}


def validate(data, project):
    require(
        set(data) == {'test', 'repo', 'commit', 'runner', 'environment', 'build', 'runs'}
        and data['test'] == TEST
        and data['repo'] == project['repo']
        and data['commit'] == project['commit']
        and all(re.fullmatch(DIGEST, data[k]) for k in ('runner', 'environment', 'build'))
        and len(data['runs']) == 3,
        'Bad scenario identity',
    )
    seen = set()
    for variant, row in zip(EXPECTED, data['runs']):
        require(
            set(row)
            == {
                'run',
                'variant',
                'events',
                'before',
                'after',
                'source',
                'error_visible',
                'mutation',
                'binding',
                'upload_passed',
            }
            and row['variant'] == variant
            and row['events'] == EXPECTED[variant]
            and row['run'] not in seen
            and re.fullmatch('[a-f0-9]{32}', row['run'])
            and re.fullmatch(DIGEST, row['source'])
            and row['mutation'] == (sha(MUTATION.encode()) if variant == 'disconnected' else None)
            and row['error_visible'] is (variant == 'denied')
            and row['upload_passed'] is (variant == 'success')
            and row['before'] == (sha(b'original') if variant == 'denied' else None)
            and row['after'] == (row['source'] if variant == 'success' else row['before'])
            and row['binding'] == binding(data, row),
            'Inconsistent interaction evidence',
        )
        seen.add(row['run'])
    return data


def binding(data, row):
    return sha(
        encode(
            [
                {k: v for k, v in data.items() if k != 'runs'},
                {k: v for k, v in row.items() if k != 'binding'},
            ]
        )
    )
