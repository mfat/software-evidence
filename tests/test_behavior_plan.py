"""The published plan and replay must describe the same reviewed release functions."""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha1
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import behavior as b, behavior_cases
from portal.core import decode, encode, sha


def entry(path, data):
    raw=data.encode()
    blob=sha1(f'blob {len(raw)}\0'.encode()+raw,usedforsecurity=False).hexdigest()
    return path,blob,raw,''


class BehaviorPlan(TestCase):
    def setUp(self):
        self.p=dict(id='sample',name='Sample',repo='other/sample',tag='v3',
                    commit='a'*40,roots=['lib'])
        self.where=dict(repo='other/reports',revision='b'*40,run=91,attempt=1)
        self.entries=[
            entry('lib/urls.py', '''raise RuntimeError("must never import")
def accepts(value):
    return value.lower().startswith(("http://", "https://"))
def unsupported(value):
    print(value)
    return value.startswith(("http://", "https://"))
'''),
            entry('lib/addresses.py', '''from urllib.parse import urlsplit
def nearby(value):
    return urlsplit(value).hostname == 'localhost'
'''),
        ]
        self.plan=b.discover(self.p,self.entries)
        self.records={self.p['id']:self.plan}
        self.states=['P'*len(t['cases']) for t in self.plan['targets']]
        self.result=dict(plan_sha256=sha(encode(self.plan)),states=self.states)
        self.source=dict(project=self.p,release=dict(commit=self.p['commit'],files=[
            dict(path=path,blob=blob,sha256=sha(raw),skip=None)
            for path,blob,raw,_ in self.entries]))

    def test_scan_only_selects_compatible_functions_without_execution(self):
        entries=self.entries+[
            entry('lib/options.py','''import re
PATTERN=re.compile('[')
def scrub_record(value):
    return PATTERN.sub('hidden',value)
'''),
            entry('lib/validate.py','''from urllib.parse import urlsplit
def diagnose(value):
    parts=urlsplit(value)
    if parts.scheme and parts.hostname and not parts.username:
        return ''
    return 'invalid'
'''),
            entry('lib/ping.py','''def available(n, probe):
    with probe(('127.0.0.1', n),timeout=1):
        return True
'''),
            entry('lib/ignored.c','void noop(void) {}'),
            entry('lib/syntax.py','if :'),
            ('lib/skip.py','d'*40,None,'Binary content')]
        with patch.object(b.extract._Selection,'load',side_effect=AssertionError), \
                patch.object(b.sandbox,'build',side_effect=AssertionError):
            plan=b.discover(self.p,entries)
            self.assertEqual(plan,b.discover(self.p,reversed(entries)))
        targets=plan['targets']
        self.assertEqual({t['contract'] for t in targets},set(behavior_cases.CONTRACTS))
        self.assertNotIn(b'must never import',encode(plan))
        self.assertNotIn(b'unsupported',encode([t['function'] for t in targets]))
        for t in targets:
            self.assertEqual(t['cases'],behavior_cases.cases(t['contract']))
            self.assertEqual({c['control'] for c in t['cases']},{True,False})
        subset=b.discover(self.p,entries,only=['lib/urls.py:accepts'])
        target,=subset['targets']
        self.assertEqual(target['function'],'accepts')
        self.assertEqual(target['line'],2)
        self.assertEqual(target['span_sha256'],sha(b'\n'.join(self.entries[0][2].split(b'\n')[1:3])))
        for missing in ['lib/urls.py:unsupported','lib/urls.py:missing','lib/skip.py:select']:
            with self.assertRaises(ValueError):
                b.discover(self.p,entries,only=['lib/urls.py:accepts',missing])
        with self.assertRaises(ValueError):
            b.discover(self.p,[])

    def test_modified_pins_and_plan_metadata_are_rejected(self):
        self.assertEqual(b.approved_sources(self.plan,self.p,self.entries),
                         {p:s for p,_,s,_ in self.entries})
        outsider=entry('lib/unreviewed.py','raise Exception("never pass this file to the worker")')
        self.assertNotIn(outsider[0],b.approved_sources(self.plan,self.p,self.entries+[outsider]))
        path,blob,raw,_=self.entries[0]
        for first in [(path,'c'*40,raw,''),(path,blob,raw+b'# change outside the function\n',''),
                      (path,blob,raw.replace(b'lower',b'casefold'),''),
                      (path,blob,None,'Git LFS pointer'),('lib/other.py',blob,raw,'')]:
            with self.subTest(change=first[:2]), self.assertRaises(ValueError):
                b.approved_sources(self.plan,self.p,[first,self.entries[1]])
        for override in [dict(commit='d'*40),dict(repo='another/sample'),dict(tag='new')]:
            with self.assertRaises(ValueError):
                b.validate_plan(self.plan,dict(self.p,**override))
        for patch_data in [dict(line=1),dict(span_sha256='f'*64),dict(dependencies=[])]:
            changed=deepcopy(self.plan)
            changed['targets'][0].update(patch_data)
            with self.assertRaises(ValueError):
                b.approved_sources(changed,self.p,self.entries)
        for change in ('target-order','case-order','control','limits','driver','image','escaped'):
            plan=deepcopy(self.plan)
            target=plan['targets'][0]
            if change=='target-order': plan['targets'].reverse()
            if change=='case-order': target['cases'].reverse()
            if change=='control': target['cases'][0]['control']=not target['cases'][0]['control']
            if change=='limits': target['limit']='No limits'
            if change=='driver': plan['programs']['portal/behavior_cases.py']='0'*64
            if change=='image': plan['image']='unrelated'
            if change=='escaped': target['path']='../outside.py'
            with self.subTest(change=change), self.assertRaises(ValueError):
                b.validate_plan(plan,self.p)

    def test_receipts_normalize_opposite_orders_and_preserve_negative_results(self):
        sequence=[]
        def fake_worker(image,target,raw,reverse):
            self.assertEqual(image,'test-image')
            self.assertEqual(set(target),set(b.FIELDS))
            self.assertEqual(target['sha256'],sha(raw))
            rows=behavior_cases.cases(target['contract'])
            sequence.append((target['function'],reverse))
            outcomes={case['id']:('fail' if i==0 else 'error' if i==1 else 'pass')
                      for i,case in enumerate(rows)}
            return dict(reversed(list(outcomes.items()))) if reverse else outcomes

        with patch.object(b,'release_files',return_value=self.entries), \
                patch.object(b.sandbox,'build',return_value='test-image'), \
                patch.object(b.sandbox,'run',side_effect=fake_worker),redirect_stdout(StringIO()):
            left=b.receipt(self.records,self.where)
            right=b.receipt(self.records,self.where,reverse=True)
        self.assertEqual(sequence,[('nearby',False),('accepts',False),('accepts',True),('nearby',True)])
        self.assertEqual(encode(left),encode(right))
        receipt=b.agreed(self.records,self.where,encode(left),sha(encode(right)))['sample']
        self.assertEqual(receipt['counts'],dict(functions=2,cases=22,controls=9,
                                               error=2,fail=2,**{'pass':18}))
        self.assertEqual(b.unpack(receipt,self.source,self.plan),left['projects']['sample'])
        self.assertEqual(b.unpack(receipt),left['projects']['sample'])
        right['projects']['sample']['states'][0]=self.states[0]
        with self.assertRaisesRegex(ValueError,'disagreed'):
            b.agreed(self.records,self.where,encode(left),sha(encode(right)))

    def test_wrong_plan_incomplete_or_unrecognized_outcomes_do_not_get_credit(self):
        with patch.object(b,'release_files',return_value=self.entries), \
                patch.object(b.sandbox,'build',return_value='test-image'), \
                patch.object(b.sandbox,'run',return_value={'unknown':'pass'}):
            with self.assertRaises(ValueError):
                b.execute(self.plan,self.p)
        for change in [dict(plan_sha256='0'*64),dict(states=self.states[:-1]),
                       dict(states=list(reversed(self.states))),dict(states=['Q'*12,'P'*10]),
                       dict(states=['P'*12,'P'*9]),dict(states=['P'*12,'P'*11]),dict(log='extra')]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                b.report(self.plan,dict(self.result,**change),self.where)
        measured=b.report(self.plan,self.result,self.where)
        with self.assertRaises(ValueError):
            b.unpack(measured,dict(self.source,project=dict(self.p,commit='9'*40)))
        for change in [dict(skip='Binary content'),dict(blob='c'*40),dict(sha256='8'*64)]:
            source=deepcopy(self.source)
            source['release']['files'][0].update(change)
            with self.assertRaises(ValueError):
                b.unpack(measured,source)
        for change in ('outcome','expected','control','counts','path','plan','origin'):
            data=deepcopy(measured)
            case=data['results'][0]['cases'][0]
            if change=='outcome': case['outcome']='fail'
            if change=='expected': case['expected']='Different expectation'
            if change=='control': case['control']=not case['control']
            if change=='counts': data['counts']['pass']+=1
            if change=='path': data['results'][0]['path']='lib/other.py'
            if change=='plan': data['plan_sha256']='4'*64
            if change=='origin': data['origin']['attempt']=0
            with self.subTest(change=change),self.assertRaises(ValueError):
                b.unpack(data,plan=self.plan)

    def test_job_outputs_round_trip_through_single_line_actions_values(self):
        from portal import behavior_cli
        env=dict(GITHUB_ACTIONS='true',GITHUB_EVENT_NAME='push',GITHUB_REF='refs/heads/main',
                 GITHUB_REPOSITORY=self.where['repo'],GITHUB_SHA=self.where['revision'],
                 GITHUB_RUN_ID='91',GITHUB_RUN_ATTEMPT='1')
        pins={'sample':self.p}
        with TemporaryDirectory() as temp,patch.dict(os.environ,env,clear=True), \
                patch.object(b,'execute',return_value=self.result),redirect_stdout(StringIO()):
            (Path(temp)/'sample.json').write_bytes(encode(self.plan))
            for job,key,variable in [('behavior','receipt','BEHAVIOR_TESTS'),
                                     ('behavior-replay','digest','BEHAVIOR_REPLAY')]:
                output=Path(temp)/job
                os.environ.update(GITHUB_JOB=job,GITHUB_OUTPUT=str(output))
                with patch.object(b.identity,'checkout',return_value=self.where['revision']):
                    self.assertEqual(behavior_cli.actions(pins,temp),0)
                line,=output.read_text().splitlines()
                name,value=line.split('=',1)
                self.assertEqual(name,key)
                os.environ[variable]=value
            observed=decode(os.environ['BEHAVIOR_TESTS'].encode())['observed_at']
            with patch.object(b.identity,'now',side_effect=AssertionError('Must retain worker time')):
                self.assertEqual(b.hosted(pins,temp),{'sample':b.report(self.plan,self.result,self.where,
                                                                       observed_at=observed)})
            for extra in (' ', '\n'):
                with patch.dict(os.environ,BEHAVIOR_TESTS=os.environ['BEHAVIOR_TESTS']+extra):
                    with self.assertRaisesRegex(ValueError,'disagreed'):
                        b.hosted(pins,temp)

    def test_hosted_requires_configured_projects_and_this_exact_attempt(self):
        message=dict(schema=b.RECEIPT,origin=self.where,generator_sha256=b.identity.generator_digest(),
                     projects=dict(sample=self.result))
        observed='2026-12-29T01:02:03+00:00'
        raw=encode(dict(receipt=message,observed_at=observed))
        hosted=dict(GITHUB_ACTIONS='true',GITHUB_EVENT_NAME='push',GITHUB_REF='refs/heads/main',
                    GITHUB_REPOSITORY=self.where['repo'],GITHUB_SHA=self.where['revision'],
                    GITHUB_RUN_ID='91',GITHUB_RUN_ATTEMPT='1',BEHAVIOR_TESTS=raw.decode().removesuffix('\n'),BEHAVIOR_REPLAY=sha(encode(message)))
        with TemporaryDirectory() as temp,patch.dict(os.environ,hosted,clear=True):
            path=Path(temp)/'sample.json'
            path.write_bytes(encode(self.plan))
            pins={'sample':self.p}
            observed=decode(os.environ['BEHAVIOR_TESTS'].encode())['observed_at']
            with patch.object(b.identity,'now',side_effect=AssertionError('Must retain worker time')):
                self.assertEqual(b.hosted(pins,temp),{'sample':b.report(self.plan,self.result,self.where,
                                                                       observed_at=observed)})
            for invalid in (None,'yesterday','2026-12-29T01:02:03','2026-12-29T01:02:03+02:00'):
                bad=encode(dict(receipt=message,observed_at=invalid)).decode().removesuffix('\n')
                with patch.dict(os.environ,BEHAVIOR_TESTS=bad),self.assertRaises(ValueError):
                    b.hosted(pins,temp)
            for key,value in [('GITHUB_REPOSITORY','other/mirror'),('GITHUB_SHA','9'*40),
                              ('GITHUB_RUN_ID','92'),('GITHUB_RUN_ATTEMPT','2'),
                              ('GITHUB_EVENT_NAME','pull_request'),('GITHUB_REF','refs/tags/v3')]:
                with self.subTest(field=key),patch.dict(os.environ,{key:value}),self.assertRaises(ValueError):
                    b.hosted(pins,temp)
            for wrong in [dict(origin=dict(self.where,attempt=True)),
                          dict(projects={}),dict(projects=dict(unregistered=self.result)),
                          dict(generator_sha256='0'*64),dict(schema='unknown'),dict(instructions='unexpected')]:
                other=encode(dict(message,**wrong))
                with self.assertRaises(ValueError):
                    b.agreed(self.records,self.where,other,sha(other))
            path.rename(path.with_name('wrong.json'))
            with self.assertRaises(ValueError):
                b.hosted(pins,temp)
