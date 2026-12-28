"""Independent fixtures for the reusable contract generators and their controls."""
from ipaddress import ip_address
import json
import re
from unittest import TestCase
from unittest.mock import Mock
from urllib.parse import urlsplit

from portal.behavior_cases import CONTRACTS, cases, run


def _web(location):
    return bool(re.match(r'^https?://',location.strip(),re.I))


def _local(url):
    hostname=urlsplit(url).hostname
    try:
        return ip_address(hostname).is_loopback
    except ValueError:
        return hostname.split('.')[-1]=='localhost'


def _check_url(url):
    try:
        parsed=urlsplit(url)
        if (parsed.scheme in {'http','https'} and parsed.hostname and '@' not in parsed.netloc
                and not _local(url)):
            return ''
    except ValueError:
        pass
    return 'Rejected'


def _filter(text):
    # Fixture with a distinct masking policy. The contract does not require a
    # particular replacement string or even the retention of credential labels.
    return re.sub(r'(?is)(?<=start-label).*(?=end-label)',' [hidden] ',text)


def _ready(port, connector):
    try:
        with connector(('127.0.0.1',port),.5):
            return True
    except OSError:
        return False


class BehaviorCases(TestCase):
    def test_cases_are_deterministic_fresh_bounded_and_public(self):
        counts={'redact-text':12,'web-address':10,'loopback-url':12,
                'public-url-error':12,'connection-ready':6}
        self.assertEqual(CONTRACTS.keys(),counts.keys())
        for contract,meta in CONTRACTS.items():
            self.assertEqual(set(meta),{'title','method','limit'})
            self.assertTrue(all(isinstance(t,str) and t.strip() for t in meta.values()))
            plan=cases(contract)
            self.assertEqual(plan,cases(contract))
            self.assertEqual(len(plan),counts[contract])
            self.assertEqual(len(set(c['id'] for c in plan)),len(plan))
            self.assertEqual({c['control'] for c in plan},{False,True})
            self.assertNotIn('SyntheticAmber',json.dumps(plan))
            self.assertNotIn('SyntheticCobalt',json.dumps(plan))
            for row in plan:
                self.assertRegex(row['id'],r'^[a-z][a-z0-9-]+$')
                self.assertEqual(set(row),{'id','input','expected','control'})
                self.assertIs(type(row['control']),bool)
                self.assertTrue(row['expected'] and row['input'])
            plan[0]['id']='edited'
            self.assertNotEqual(plan,cases(contract))

    def test_all_fixtures_pass_both_orders_once_per_case(self):
        for contract,function in [('redact-text',_filter),('web-address',_web),
                                  ('loopback-url',_local),('public-url-error',_check_url),
                                  ('connection-ready',_ready)]:
            plan=cases(contract)
            for row in plan+plan[::-1]:
                with self.subTest(contract=contract,case=row['id']):
                    observer=Mock(wraps=function)
                    self.assertEqual(run(contract,observer,row['id']),'pass')
                    observer.assert_called_once()

    def test_broken_implementations_have_contrasting_results(self):
        for contract,function in [
            ('redact-text',lambda text:text),
            ('redact-text',lambda text:text.replace('SyntheticAmber','').replace('SyntheticCobalt','')),
            ('web-address',lambda location:True),
            ('web-address',lambda location:location.startswith(('http://','https://'))),
            ('loopback-url',lambda url:'localhost' in url),
            ('public-url-error',lambda url:''),
            ('public-url-error',lambda url:'Always reject'),
        ]:
            with self.subTest(contract=contract):
                outcomes={run(contract,function,c['id']) for c in cases(contract)}
                self.assertEqual(outcomes,{'pass','fail'})

    def test_partial_redaction_empty_message_and_coerced_booleans_fail(self):
        for function in (lambda s:'',lambda s:s.upper(),lambda s:s.replace('SyntheticAmber','')):
            self.assertEqual(run('redact-text',function,'two-fields'),'fail')
        self.assertEqual(run('public-url-error',lambda s:'  ','localhost'),'fail')
        self.assertEqual(run('web-address',lambda s:1,'http-plain'),'fail')
        self.assertEqual(run('loopback-url',lambda s:0,'lookalike'),'fail')

    def test_connection_checks_require_the_right_request_and_cleanup(self):
        def wrong(host='127.0.0.1',offset=0,timeout=1):
            def function(port,connector):
                try:
                    with connector((host,port+offset),timeout=timeout):
                        return True
                except OSError:
                    return False
            return function

        for candidate in [wrong('192.0.2.1'),wrong(offset=1),wrong(timeout=None),
                          wrong(timeout=True),wrong(timeout=0),wrong(timeout=2)]:
            for row in cases('connection-ready'):
                self.assertEqual(run('connection-ready',candidate,row['id']),'fail')
        for candidate in [
            lambda p,c:True,lambda p,c:bool(c(('127.0.0.1',p),1)),
            lambda p,c:bool(c(('127.0.0.1',p),1).__enter__()),
            lambda p,c:_ready(p,c) and _ready(p,c),
        ]:
            self.assertEqual(run('connection-ready',candidate,'port-8123-success'),'fail')
        self.assertEqual(run('connection-ready',lambda p,c:False,'port-49152-refusal'),'fail')

    def test_missing_cases_and_target_exceptions_return_no_text(self):
        with self.assertRaises(ValueError):
            cases('not-a-contract')
        target=Mock(side_effect=RuntimeError('private diagnostic'))
        for contract,ident in [('missing','path'),('web-address','unknown'),('redact-text',''),
                               (None,'path'),('connection-ready',[])]:
            self.assertEqual(run(contract,target,ident),'error')
        target.assert_not_called()
        for contract in CONTRACTS:
            self.assertEqual(run(contract,target,cases(contract)[0]['id']),'error')
        self.assertEqual(target.call_count,len(CONTRACTS))
