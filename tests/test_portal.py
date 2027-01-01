import copy
import json
import tempfile
import unittest
from pathlib import Path
from portal.core import load, build, verify, read, sha, encode, DATA

class TestPortal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'site'
        self.data, self.snapshot = load(DATA)
        self.pin = build(self.root,self.data,self.snapshot)

    def test_baseline(self):
        report = verify(self.root, expected=self.pin)
        self.assertEqual(report['questions'],6)
        self.assertEqual(report['spans'],20)
        self.assertEqual(report['summary_count'],4)
        self.assertEqual(report['pin'],'match')

    def test_tamper(self):
        path=next((self.root/'sshpilot'/'records').glob('*.json'))
        path.write_bytes(path.read_bytes()+b'\n')
        with self.assertRaises(ValueError):
            verify(self.root)
        with self.assertRaises(ValueError):
            verify(self.root,expected='a'*64)

    def test_repeat(self):
        self.assertEqual(self.pin,build(self.root,self.data,self.snapshot))
        self.assertEqual(self.pin,build(self.root.parent/'another',self.data,self.snapshot))

    def test_record_stability(self):
        idx=self.root/'sshpilot/evidence.json'
        before=idx.read_bytes()
        self.snapshot['sshpilot']['issues']['1362']='closed'
        self.snapshot['sshpilot']['main_files'].clear()
        pin=build(self.root,self.data,self.snapshot)
        self.assertEqual(idx.read_bytes(),before)
        self.assertNotEqual(pin,self.pin)
        self.assertIn('Review needed',(self.root/'answers.html').read_text())

    def test_invalid_inputs_preserve_build(self):
        for field,bad in [('blob','1'*40),('path','../bad'),('lines',[1,5000]),('excerpt','')]:
            data=copy.deepcopy(self.data)
            data['entries'][0]['sources'][0][field]=bad
            with self.assertRaises(ValueError):
                build(self.root,data,self.snapshot)
            verify(self.root,expected=self.pin)

    def test_unsafe_target(self):
        with self.assertRaises(ValueError):
            build(self.root.parent,self.data,self.snapshot)

    def test_duplicate_question_and_mixed_release(self):
        row=copy.deepcopy(self.data['entries'][0])
        self.data['entries'].append(row)
        with self.assertRaises(ValueError):build(self.root,self.data,self.snapshot)
        self.data['entries'].pop()
        next(r['run'] for r in self.data['entries'] if r['run'])['commit']='f'*40
        with self.assertRaises(ValueError):build(self.root,self.data,self.snapshot)

    def test_text_is_inert(self):
        bad = '<script>alert(1)</script>'
        self.data['entries'][0]['summary']=bad
        build(self.root,self.data,self.snapshot)
        html=(self.root/'answers.html').read_text()
        self.assertNotIn(bad,html)
        self.assertIn('&lt;script&gt;',html)

    def test_validation_of_wrong_pin(self):
        with self.assertRaises(ValueError):verify(self.root,expected='b'*64)

    def test_native_json(self):
        with self.assertRaises(ValueError): read_invalid(self.root.parent)
        self.assertEqual(encode({'b':1,'a':'✓'}),'{"a":"✓","b":1}\n'.encode())

def read_invalid(base):
    p=base/'bad.json'
    p.write_text('{"k":1,"k":2}')
    read(p)
