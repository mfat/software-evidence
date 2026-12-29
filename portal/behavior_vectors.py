"""Closed vocabulary for proposed single-string tests and contrasting controls.

The same module expands reviewed IDs on the host and inside the isolated worker.
Only built-in literal values ever reach the selected function.
"""
import json


_VALUES = {
    'true': True,
    'false': False,
    'empty': '',
    'space': ' ',
    'tab': '\t',
    'zero': '0',
    'one': '1',
    'two': '2',
    'ten': '10',
    'minus-one': '-1',
    'a': 'a',
    'upper-a': 'A',
    'b': 'b',
    'alpha': 'alpha',
    'upper-alpha': 'ALPHA',
    'padded-alpha': '  AlPhA  ',
    'beta': 'beta',
    'text-true': 'true',
    'text-false': 'false',
    'upper-true': 'TRUE',
    'upper-false': 'FALSE',
    'padded-true': ' TrUe ',
    'padded-false': ' FaLsE ',
    'yes': 'yes',
    'no': 'no',
    'upper-yes': 'YES',
    'padded-yes': ' YeS ',
    'on': 'on',
    'off': 'off',
    'none': 'none',
    'null': 'null',
    'localhost': 'localhost',
    'localdomain': 'localhost.localdomain',
    'local-subdomain': 'node.localhost',
    'local-dot': 'LOCALHOST.',
    'local-lookalike': 'localhost.example.invalid',
    'domain': 'example.invalid',
    'subdomain': 'node.example.invalid',
    'ipv4-loopback': '127.0.0.1',
    'ipv4-other-loopback': '127.0.0.2',
    'ipv4-any': '0.0.0.0',
    'ipv4-example': '192.0.2.1',
    'ipv6-loopback': '::1',
    'ipv6-any': '::',
    'ipv6-example': '2001:db8::1',
    'path-root': '/',
    'path-live': '/live',
    'path-feed': '/feed/sample.m3u8',
    'path-encoded': '/sample%20file',
    'path-relative': 'sample/file',
    'http-root': 'http://example.invalid/',
    'https-host': 'https://example.invalid',
    'https-live': 'https://example.invalid/live',
    'https-query': 'https://example.invalid/live?token=SyntheticAmber',
    'https-fragment': 'https://example.invalid/feed/sample.m3u8#section',
    'https-userinfo': 'https://user:SyntheticAmber@example.invalid/live',
    'https-encoded': 'https://example.invalid/sample%20file?format=test#part',
    'https-local': 'https://localhost:8443/',
    'https-ipv6': 'https://[::1]/live',
    'rtsp-live': 'rtsp://example.invalid:8554/live',
    'rtsp-feed': 'rtsp://user:SyntheticAmber@example.invalid/feed/sample.m3u8?mode=test#part',
    'relative-query': 'sample/file?mode=test',
    'query-only': '?mode=test',
    'fragment-only': '#section',
}


def vocabulary():
    """Return a fresh ID-to-literal dictionary. Boolean IDs are output-only."""
    return _VALUES.copy()


def _validate(pairs):
    """Validate the entire proposal before even the first case can run."""
    if type(pairs) is not list or not 1 <= len(pairs) <= 8:
        raise ValueError('Expected one to eight pairs')
    seen = set()
    output_type = None
    rows = []
    for number, pair in enumerate(pairs, 1):
        if (type(pair) is not dict or len(pair) != 4
                or not all(type(key) is str for key in pair)
                or pair.keys() != {'input', 'expect', 'control', 'control_expect'}):
            raise ValueError('Expected exactly four fields per pair')
        if not all(type(key) is str and key in _VALUES for key in pair.values()):
            raise ValueError('Unknown vocabulary ID')
        if pair['expect'] == pair['control_expect']:
            raise ValueError('The control must predict a different result')

        for control, given, predicted in ((False, 'input', 'expect'), (True, 'control', 'control_expect')):
            value = _VALUES[pair[given]]
            expected = _VALUES[pair[predicted]]
            if type(value) is not str or value in seen:
                raise ValueError('Each input must be a distinct string')
            seen.add(value)
            if output_type is None:
                output_type = type(expected)
            if type(expected) is not output_type:
                raise ValueError('Predictions must have one consistent result type')
            ident = f'pair-{number}' + ('-control' if control else '')
            rows.append((ident, value, expected, control))
    return rows


def cases(pairs):
    """Render the exact synthetic input and predicted value as JSON literals."""
    return [dict(id=ident, input=json.dumps(value), expected=json.dumps(expected), control=control)
            for ident, value, expected, control in _validate(pairs)]


def run(pairs, function, case_id):
    """Invoke a selected function once and expose only the comparison outcome."""
    if type(case_id) is not str:
        return 'error'
    try:
        for ident, value, expected, _ in _validate(pairs):
            if ident == case_id:
                actual = function(value)
                return 'pass' if type(actual) is type(expected) and actual == expected else 'fail'
    except Exception:
        return 'error'
    return 'error'
