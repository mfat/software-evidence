"""Historical publications use isolated synthetic site directories."""
import importlib.util
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from portal.archive import add_archive, capture, ensure_current
from portal.core import DATA, FORMAT, decode, encode, inventory, read, sha
from portal.trust import make_declaration


@unittest.skipUnless(all(importlib.util.find_spec(n) for n in ('yaml', 'jsonschema')),
                     'requires the optional declaration validator')
class PublicationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)/'archive'
        self.root = Path(tmp.name)/'site'
        self.root.mkdir()
        shutil.copytree(DATA/'archive', self.folder)
        self.old_path = next(p for p in sorted(self.folder.glob('*.json'))
                             if read(p)['index']['project'] == 'sshpilot' and read(p)['previous'] is None)
        self.old = read(self.old_path)
        # Tests evolve only the first SSH Pilot publication, independently of
        # any corrections maintainers may append to their actual archive.
        for p in self.folder.glob('*.json'):
            if p != self.old_path:
                p.unlink()
        self.item = read(self.old_path)
        self.index = self.item['index']
        self.snapshot = self.item['observation']
        self.profile = read(DATA/'publishers.json')['sshpilot']

    def site(self, *, regenerated=False, archive=False):
        index = self.index
        files = {'snapshot.json': encode({'sshpilot': self.snapshot})}
        for record, ref in zip(self.item['records'], index['claims']):
            raw = encode(record)
            ref['digest'] = sha(raw)
            files[f'sshpilot/records/{sha(raw)}.json'] = raw
            files[f'sshpilot/claims/{sha(raw)}/index.html'] = b'visible'
        raw = encode(index)
        h = sha(raw)
        files['sshpilot/evidence.json'] = files[f'sshpilot/indexes/{h}.json'] = raw
        files['catalog.json'] = encode(dict(schema=FORMAT, trust='publisher', order=['sshpilot'],
                                            indexes={'sshpilot': h}))
        files['sshpilot/trust.md'] = (make_declaration('sshpilot', index, h, self.profile)
                                      if regenerated else self.item['declaration'].encode())
        if archive:
            add_archive(files, self.folder)
        files['SHA256SUMS'] = inventory(files)
        shutil.rmtree(self.root)
        for name, value in files.items():
            path = self.root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        return files

    def test_repeat_and_daily_refresh_do_not_add_publications(self):
        self.snapshot['main_files'].clear()
        self.snapshot['checked_at'] = '2027-01-02'
        files = self.site(archive=True)
        ensure_current(self.root, self.folder)
        self.assertEqual([],capture(self.root, self.folder, date='2027-01-02', note='No changes'))
        self.assertEqual(files['history/entries/'+self.old_path.name], self.old_path.read_bytes())
        self.assertEqual(len(list(self.folder.iterdir())),1)

    def test_correction_restores_permalinks_and_retains_old_bytes(self):
        first = self.old_path.read_bytes()
        self.item['records'][0]['summary'] = 'Updated explanation.'
        self.site(regenerated=True, archive=True)
        with self.assertRaisesRegex(ValueError, 'Capture'):
            ensure_current(self.root, self.folder)
        created, = capture(self.root,self.folder,date='2026-12-28',note='Corrected <em>summary</em>.')
        files = self.site(regenerated=True,archive=True)
        ensure_current(self.root, self.folder)
        self.assertEqual(self.old_path.read_bytes(),first)
        most_recent, old = decode(files['history/catalog.json'])['entries']
        self.assertEqual(most_recent['digest'],created)
        self.assertEqual(most_recent['kind'],'Correction')
        self.assertEqual(most_recent['previous'],old['digest'])
        change, = most_recent['changes']
        self.assertEqual(change['old'],self.old['index']['claims'][0]['digest'])
        self.assertEqual(change['new'],self.index['claims'][0]['digest'])
        self.assertIn(b'Previous answer',files['history/index.html'])
        self.assertIn(b'Corrected &lt;em&gt;',files['history/index.html'])
        digest = self.old['index']['claims'][0]['digest']
        self.assertEqual(sha(files['sshpilot/records/'+digest+'.json']),digest)
        self.assertIn(b'Archived',files['sshpilot/claims/'+digest+'/index.html'])
        self.assertEqual(files['history/declarations/'+old['declaration_sha256']+'.md'],
                         self.old['declaration'].encode())
        self.assertEqual(sha(files['sshpilot/indexes/'+old['index_sha256']+'.json']),old['index_sha256'])
        self.old_path.unlink()
        with self.assertRaisesRegex(ValueError,'Missing ancestor'):
            add_archive({},self.folder)

    def test_new_tag_keeps_prior_evidence(self):
        self.index['tag'] = 'v9.0.0'
        for record in self.item['records']:
            record['release']['tag'] = self.index['tag']
        self.site(regenerated=True)
        capture(self.root,self.folder,date='2027-03-01',note='Another release.')
        files = self.site(regenerated=True,archive=True)
        entries = decode(files['history/catalog.json'])['entries']
        self.assertEqual([e['kind'] for e in entries],['Release','Release'])
        self.assertEqual(entries[0]['tag'],'v9.0.0')
        self.assertEqual(entries[1]['tag'],self.old['index']['tag'])

    def test_fail_closed_on_partial_or_changed_content(self):
        self.site()
        with self.assertRaisesRegex(ValueError,'Archive date'):
            capture(self.root,self.folder,date='20261228',note='Malformed date')
        with self.assertRaisesRegex(ValueError,'note'):
            capture(self.root,self.folder,date='2026-12-28',note=' ')
        bad = {'sshpilot/indexes/'+sha(encode(self.index))+'.json': b'changed'}
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            add_archive(bad,self.folder)
        self.old_path.write_bytes(self.old_path.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'Changed publication'):
            add_archive({},self.folder)

    def test_bad_declaration_binding_or_diverging_history_is_rejected(self):
        self.item['records'][0]['summary'] = 'New text with a stale declaration.'
        self.site()
        with self.assertRaisesRegex(ValueError,'another index'):
            capture(self.root,self.folder,date='2026-12-29',note='Correction.')
        self.assertEqual(list(self.folder.iterdir()),[self.old_path])
        other = encode(dict(self.old,note='Conflicting first entry'))
        (self.folder/(sha(other)+'.json')).write_bytes(other)
        with self.assertRaisesRegex(ValueError,'Forked'):
            add_archive({},self.folder)

    def test_rollbacks_and_retargeted_tags_are_rejected(self):
        self.item['records'][0]['summary']='New release explanation'
        self.site(regenerated=True)
        with self.assertRaisesRegex(ValueError,'backdate'):
            capture(self.root,self.folder,date='2026-11-01',note='Backdated')
        self.index['commit'] = self.snapshot['latest_sha'] = 'c'*40
        for record in self.item['records']:
            record['release']['commit']=self.index['commit']
            if record['run']:
                record['run']['commit']=self.index['commit']
        self.site(regenerated=True)
        with self.assertRaisesRegex(ValueError,'Release tag moved'):
            capture(self.root,self.folder,date='2026-12-29',note='Test tag')

    def test_map_corrections_retain_prior_source_links(self):
        self.site(archive=True)
        plans=read(DATA/'architecture.json')
        # Anchor the fixture to its own archived release, even after new releases.
        plans['sshpilot']=dict(commit=self.index['commit'],notes={},flows=[])
        plan=plans['sshpilot']
        for ident in ('read','write'):
            plan['notes'][ident]=dict(path='src/file.py',blob='a'*40,line=len(ident),column=1,
                                     symbol=ident,label=ident,description='First <draft>')
        plan['flows'].append(dict(steps=['read','write'],name='File update',limit='One branch only.'))
        def freeze():
            return capture(self.root,self.folder,date='2026-12-28',note='Update map.',plans=plans)
        initial,=freeze()
        files=self.site(archive=True)
        old_page=files['history/architecture/'+initial+'.html']
        self.assertIn(b'First &lt;draft&gt;',old_page)
        self.assertIn(b'src/file.py#L4',old_page)
        self.assertEqual(freeze(),[])
        plan['notes']['read']['description']='Read from disk.'
        revised,=freeze()
        files=self.site(archive=True)
        self.assertEqual(files['history/architecture/'+initial+'.html'],old_page)
        self.assertIn(b'Read from disk.',files['history/architecture/'+revised+'.html'])
        self.assertEqual(decode(files['history/catalog.json'])['entries'][0]['kind'],'Architecture update')
        plan['commit']='a'*40
        with self.assertRaisesRegex(ValueError,'different release'):
            freeze()

    def test_archived_execution_rejects_modification_and_missing_release(self):
        archive=self.folder.parent/'probe-history'
        archive.mkdir()
        src=next((DATA/'probe-history').glob('*.json'))
        target=archive/src.name
        target.write_bytes(src.read_bytes())
        with self.assertRaisesRegex(ValueError,'no corresponding release'):
            add_archive({},self.folder)
        target.write_bytes(src.read_bytes()+b' ')
        with self.assertRaisesRegex(ValueError,'Changed test report'):
            add_archive({},self.folder)
        files={}
        add_archive(files,DATA/'archive')
        self.assertEqual(files['history/tests/'+src.name],src.read_bytes())
        self.assertIn(src.stem.encode(),files['history/index.html'])
