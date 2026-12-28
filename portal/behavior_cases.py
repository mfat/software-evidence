"""Finite, deterministic Python behavior contracts. Only case descriptions are public.

The isolated worker supplies a reviewed function. No case accepts executable input,
uses a live network connection or returns the function's text or exceptions.
"""

CONTRACTS = {
    'redact-text': dict(
        title='Sensitive text in log messages',
        method='Place synthetic markers in selected fields, URL passwords and authorization headers. '
               'Check that the markers disappear while unrelated text survives.',
        limit='This checks the returned text for literal markers. It cannot establish what gets logged '
              'elsewhere or detect every encoding or spelling.'),
    'web-address': dict(
        title='Web address recognition',
        method='Vary the scheme, capitalization and surrounding whitespace. Compare each answer with '
               'the expected Boolean for an HTTP or HTTPS prefix.',
        limit='Prefix recognition does not validate an address or establish whether a request is sent.'),
    'loopback-url': dict(
        title='Loopback host recognition',
        method='Compare URL host classifications for loopback addresses, local names, unrelated hosts '
               'and lookalike text in other parts of a URL.',
        limit='Only the supplied spellings are covered. No DNS lookup, redirect or network request is tested.'),
    'public-url-error': dict(
        title='URL acceptance and rejection',
        method='Expect an empty string for ordinary HTTP and HTTPS examples and a nonempty message '
               'for the selected malformed, unsupported, local or credential-bearing addresses.',
        limit='A message is checked only for presence. Whether a caller honors it or connects to the address '
              'is outside this check.'),
    'connection-ready': dict(
        title='Local connection readiness',
        method='Inject a simulated connector at two ports. Check the loopback destination, timeout, '
               'resource lifetime and response to success, refusal and timeout.',
        limit='No real sockets are opened. The test cannot measure elapsed time or confirm a service is running.'),
}


def _redactions():
    # Keep each sentinel independent from the text that identifies its field.
    first, second = 'SyntheticAmber', 'SyntheticCobalt'
    fields = (
        ('password', 'A password field', 'password=' + first),
        ('mixed-token', 'A mixed-case token field', 'ToKeN: ' + first),
        ('quoted-secret', 'A quoted secret containing a space', '"secret": "' + first + ' ' + second + '"'),
        ('api-key', 'A hyphenated API key field', 'api-key=' + first),
        ('url-password', 'A password in an HTTPS URL', 'https://user:' + first + '@example.invalid/'),
        ('two-fields', 'Two sensitive fields in one line', 'password=' + first + ', token=' + second),
    )
    hide = 'Both surrounding labels remain and no synthetic secret marker remains.'
    for ident, label, fragment in fields:
        yield ident, label, hide, False, 'start-label ' + fragment + ' end-label', None
    for scheme in ('Basic', 'Bearer', 'Digest'):
        message = 'start-label\nAuthorization: ' + scheme + ' ' + first + '\r\nend-label'
        yield 'header-' + scheme.lower(), scheme + ' authorization header', hide, False, message, None
    for ident, label, message in (
        ('public-value','The same marker in an ordinary status field','status=' + first),
        ('public-url','An HTTPS URL without credentials','https://example.invalid/guide'),
        ('plain-line','Plain diagnostic text','Loaded the last page.'),
    ):
        yield ident, label, 'The complete original text remains unchanged.', True, message, message


def _web_addresses():
    for scheme in ('http','https'):
        url = scheme + '://example.invalid/'
        for kind, label, value in (
            ('plain', 'ordinary spelling', url),
            ('upper', 'uppercase scheme', scheme.upper() + '://example.invalid/'),
            ('padded', 'surrounding whitespace', '  ' + url + '\t'),
        ):
            yield f'{scheme}-{kind}', f'{scheme.upper()} address with {label}', 'Returns true.', False, value, True
    for ident, label, value in (
        ('empty','An empty string',''),
        ('path','An ordinary local path','/sample/guide.xml'),
        ('other-scheme','An FTP address','ftp://example.invalid/'),
        ('embedded','An HTTP prefix in the middle of a string','prefix http://example.invalid/'),
    ):
        yield ident, label, 'Returns false.', True, value, False


def _loopbacks():
    hosts = (
        ('localhost','localhost','The localhost name',True),
        ('subdomain','node.localhost','A subdomain of localhost',True),
        ('ipv4','127.0.0.1','An IPv4 loopback address',True),
        ('ipv4-other','127.0.0.2','A second address in the IPv4 loopback range',True),
        ('ipv6','[::1]','The IPv6 loopback address',True),
        ('lookalike','localhost.example.invalid','A name that starts with localhost',False),
    )
    for ident, host, label, expected in hosts:
        yield ident, label, f'Returns {str(expected).lower()}.', not expected, 'http://' + host + '/', expected
    for ident, label, url, expected in (
        ('mixed-case','Uppercase local name with an explicit port','https://LOCALHOST:8443/',True),
        ('ipv6-port','IPv6 loopback with a port','https://[::1]:8443/',True),
        ('ipv4-remote','A documentation IPv4 address','http://192.0.2.1/',False),
        ('ipv6-remote','A documentation IPv6 address','http://[2001:db8::1]/',False),
        ('path','A local name in the path only','https://example.invalid/localhost',False),
        ('userinfo','A loopback address in the username only','https://127.0.0.1@example.invalid/',False),
    ):
        yield ident, label, f'Returns {str(expected).lower()}.', not expected, url, expected


def _url_errors():
    for scheme in ('http','https'):
        for ident, label, authority in (
            ('ordinary','ordinary host','example.invalid'),
            ('port','explicit port','example.invalid:8443'),
        ):
            url = scheme + '://' + authority + '/sample'
            yield f'{scheme}-{ident}', f'{scheme.upper()} URL with {label}', 'Returns an empty string.', True, url, False
    for ident, label, url in (
        ('unsupported','An FTP URL','ftp://example.invalid/'),
        ('missing-host','An HTTPS URL without a host','https:///sample'),
        ('brackets','An unmatched IPv6 bracket','http://[::1/sample'),
        ('username','An embedded username','https://user@example.invalid/'),
        ('password','A username and synthetic password','https://user:SyntheticAmber@example.invalid/'),
        ('localhost','A localhost URL','https://localhost/'),
        ('ipv4','IPv4 loopback','http://127.0.0.1/'),
        ('ipv6','IPv6 loopback','http://[::1]/'),
    ):
        yield ident, label, 'Returns a nonempty error message.', False, url, True


def _connections():
    for port in (8123,49152):
        for mode in ('success','refusal','timeout'):
            expected = ('Returns true after entering and leaving the connection context.' if mode=='success'
                        else 'Returns false without entering a connection context.')
            yield (f'port-{port}-{mode}', f'Simulated {mode} at port {port}',
                   'One call to 127.0.0.1 on this port with a positive timeout of at most one second. ' + expected,
                   mode!='success',port,mode)


_TEMPLATES = {
    'redact-text': _redactions, 'web-address': _web_addresses, 'loopback-url': _loopbacks,
    'public-url-error': _url_errors, 'connection-ready': _connections,
}


def cases(contract):
    """Generate new public dictionaries, independent of prior calls and run order."""
    if contract not in _TEMPLATES:
        raise ValueError('Unknown behavioral contract')
    return [dict(id=ident,input=label,expected=expected,control=control)
            for ident,label,expected,control,_,_ in _TEMPLATES[contract]()]


def _ready(function, port, mode):
    events = []

    class Connection:
        def __enter__(self):
            events.append('enter')
            return self

        def __exit__(self, exc_type, *_):
            events.append('exit' if exc_type is None else 'exception')

    def connect(address, timeout=None):
        correct = (type(address) is tuple and len(address)==2 and type(address[0]) is str
                   and address[0]=='127.0.0.1' and type(address[1]) is int and address[1]==port
                   and type(timeout) in (int,float) and 0 < timeout <= 1)
        events.append('connect' if correct else 'wrong-request')
        if mode=='refusal':
            raise ConnectionRefusedError
        if mode=='timeout':
            raise TimeoutError
        return Connection()

    ready = function(port, connect)
    if mode=='success':
        return events==['connect','enter','exit'] and ready is True
    return events==['connect'] and ready is False


def _check(contract, function, value, expected):
    if contract=='connection-ready':
        return _ready(function,value,expected)
    answer = function(value)
    if contract=='redact-text':
        if type(answer) is not str:
            return False
        if expected is not None:
            return answer==expected
        folded = answer.casefold()
        return ('syntheticamber' not in folded and 'syntheticcobalt' not in folded
                and answer.startswith('start-label') and answer.endswith('end-label'))
    if contract=='public-url-error':
        return type(answer) is str and (bool(answer.strip()) if expected else answer=='')
    return answer is expected


def run(contract, function, case_id):
    """Invoke one function once for a known case. Never emit raw results or errors."""
    if type(contract) is not str or type(case_id) is not str or contract not in _TEMPLATES:
        return 'error'
    for ident,_,_,_,value,expected in _TEMPLATES[contract]():
        if ident==case_id:
            try:
                return 'pass' if _check(contract,function,value,expected) else 'fail'
            except Exception:
                return 'error'
    return 'error'
