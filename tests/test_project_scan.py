"""Reproducibility tests for source-only project inventories, including mixed trees."""
from copy import deepcopy
import hashlib
from unittest import TestCase

from portal import project_scan as scanner
from portal.core import decode, encode, sha


def entry(path, raw):
    blob = hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw,usedforsecurity=False).hexdigest()
    return path,blob,raw,''


def identity(call):
    row = {k:v for k,v in call.items() if k!='id'}
    return sha(encode(dict(project='example',commit='a'*40,**row)))


class ProjectScan(TestCase):
    def scan(self,*entries):
        return scanner.scan('example','a'*40,iter(entries))

    def test_multi_language_reproducible_by_path_with_exact_line_and_file_hashes(self):
        python = b'from subprocess import run as r\r\nr(\r\n ["SECRET-ARG"], shell=False)\r\n'
        inputs = [entry('src/main.py',python),
                  entry('src/net.h',b'static int a(void) { return socket(AF_INET, SOCK_STREAM, 0); }'),
                  entry('lib/other.c',b'void f(void) { kill(pid, sig); }'),
                  entry('src/empty.py',b'')]
        report = self.scan(*inputs)
        self.assertEqual(report,self.scan(*reversed(inputs)))
        scanner.validate('example',decode(encode(report)))
        self.assertEqual(report['counts'],dict(files=4,read=4,skipped=0,calls=3,matched=2,unresolved=1))
        other, proc, net = report['calls']
        self.assertIsNone(other['observation'])
        self.assertEqual(net['observation']['id'],'c.socket.ipv4')
        self.assertEqual(proc['observation']['id'],'py.process.shell-off')
        self.assertEqual((proc['line'],proc['end'],proc['column']),(2,3,1))
        self.assertEqual(proc['span_sha256'],sha(python.split(b'\n',1)[1][:-1]))
        self.assertEqual(report['files'][2]['sha256'],sha(python))
        self.assertNotIn(b'SECRET-ARG',encode(report))
        for row in report['calls']:
            self.assertEqual(row['id'],identity(row))
        for project,commit in [('example','b'*40),('second','a'*40)]:
            alternate = scanner.scan(project,commit,inputs)
            self.assertNotEqual(alternate['calls'][1]['id'],proc['id'])

    def test_near_matches_and_project_specific_helpers_do_not_inherit_facts(self):
        report = self.scan(entry('actions.py',b"""import subprocess
subprocess.run(command, shell=flag)
subprocess.run(command, shell=False, **options)
self._password_lookup(connection_id)
self._askpass_listener.listen(askpass_queue_limit)
import keyring
keyring.set_password("svc","name","SYNTHETIC")
"""),entry('service.c',b"""void test(void) {
  kill(pid, 1);
  flick_plugins_set_enabled(app, module, FALSE);
  socket(AF_INET, SOCK_DGRAM, 0);
}"""))
        self.assertEqual(report['counts']['unresolved'],5)
        self.assertFalse({'flick_plugins_set_enabled','self._password_lookup'} & {r['symbol'] for r in report['calls']})
        self.assertEqual([r['observation']['id'] for r in report['calls'] if r['observation']],
                         ['py.credentials.keyring-store'])
        self.assertNotIn(b'SYNTHETIC',encode(report))

    def test_errors_and_empty_files_remain_visible_without_running_target_code(self):
        sources = [entry('bad.py',b'syntax: ? "PRIVATE PARSER ERROR"'),
                   entry('other.py',b'\xff'),
                   entry('binary.c',b'\x00binary'),
                   entry('empty.py',b''),
                   entry('newlines.py',b'import os\ros.system(x)'),
                   entry('stop.py',b'raise RuntimeError("Must never run")'),
                   ('link.py','b'*40,None,'Non-regular entry, including symlinks'),
                   ('strange\\nname.py','b'*40,None,'Unsupported source path')]
        report = self.scan(*sources)
        self.assertEqual(report['counts'],dict(files=8,read=2,skipped=6,calls=0,matched=0,unresolved=0))
        self.assertEqual(report['files'][0]['skip'],'Parser could not read this file')
        self.assertNotIn(b'PRIVATE PARSER ERROR',encode(report))
        self.assertEqual(self.scan()['counts']['read'],0)

    def test_reject_malformed_inputs(self):
        for item in [entry('../test.py',b''),entry('/absolute.py',b''),entry('web.js.txt',b''),
                     ('lost.py','1'*40,None,''),('wrong.py','0'*40,b'x=1',''),
                     ('skip.py','2'*40,None,'arbitrary repository message')]:
            with self.subTest(path=item[0]),self.assertRaises(ValueError):
                self.scan(item)
        row = entry('same.py',b'')
        with self.assertRaises(ValueError):
            self.scan(row,row)

    def test_reject_forged_records_even_with_recomputed_ids(self):
        original = self.scan(entry('a.py',b'import subprocess\nsubprocess.run(args,shell=True)'))
        observation = original['calls'][0]['observation']
        for change in [dict(blob='0'*40),dict(path='b.py'),dict(line=True),dict(end=1),
                       dict(span_sha256='1'),dict(category='network'),dict(rule='c.launch'),
                       dict(symbol='os.system'),dict(language='c'),dict(raw='unwanted'),
                       dict(observation=dict(observation,claim='Arbitrary claim')),
                       dict(observation=dict(observation,id='py.process.shell-off'))]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                revision = deepcopy(original)
                row = revision['calls'][0]
                row.update(change)
                row['id'] = identity(row)
                scanner.validate('example',revision)

    def test_reject_conflicting_metadata_for_identical_source_bytes(self):
        raw = b'import subprocess\nsubprocess.run(x); subprocess.run(y)'
        original = self.scan(entry('a.py',raw),entry('b.py',raw))
        for change in [dict(category='network',rule='py.http'),dict(span_sha256='a'*64)]:
            revision = deepcopy(original)
            row = revision['calls'][0]
            row.update(change)
            row['id'] = identity(row)
            with self.assertRaises(ValueError):
                scanner.validate('example',revision)
        original['files'][1]['sha256'] = 'a'*64
        with self.assertRaises(ValueError):
            scanner.validate('example',original)

    def test_reject_inconsistent_totals_order_and_selection(self):
        report = self.scan(entry('a.c',b'void test(void) { kill(pid, 0); kill(pid, 0); }'),
                           entry('b.py',b''))
        self.assertNotEqual(report['calls'][0]['id'],report['calls'][1]['id'])
        for change in [dict(commit='b'*40),dict(counts=dict(report['counts'],calls=0)),
                       dict(counts=dict(report['counts'],skipped=False)),
                       dict(calls=report['calls'][::-1]),dict(calls=[report['calls'][0]]*2),
                       dict(files=report['files'][::-1]),dict(extra='field')]:
            with self.subTest(field=list(change)),self.assertRaises(ValueError):
                scanner.validate('example',dict(report,**change))
