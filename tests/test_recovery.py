"""Restore the exact last verified pages without trusting a download or rerunning code."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from portal import deployed, project_site, recovery
from portal.core import decode, encode, inventory, sha
from tests.test_release_history import documents, FIRST


class Recovery(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.artifact, self.out = self.root / 'retained', self.root / 'public'
        self.site, self.record = self.artifact / 'site', self.artifact / 'receipt.json'
        doc = documents('v1', 'a' * 40)
        self.source = dict(sample=doc['report'])
        self.files = project_site.render(self.source, tests=dict(sample=doc['result']))
        self.retain()

    def retain(self):
        self.files['SHA256SUMS'] = inventory(self.files)
        self.pin = sha(self.files['SHA256SUMS'])
        self.receipt = dict(schema=deployed.SCHEMA, base='https://example.github.io/demo/',
                            checked_at=FIRST, manifest_sha256=self.pin,
                            files={k: sha(v) for k, v in self.files.items() if k != '.nojekyll'})
        self.record.parent.mkdir(exist_ok=True)
        self.record.write_bytes(encode(self.receipt))
        for name, raw in self.files.items():
            target = self.site / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(raw)

    def reject(self):
        with self.assertRaises(ValueError):
            recovery.restore(self.artifact, self.pin, self.out)
        self.assertFalse(self.out.exists())

    def test_restore_source_and_behavior_sites_byte_for_byte(self):
        for files, target in ((self.files, 'behavior'), (project_site.render(self.source), 'source')):
            self.files = files
            self.artifact.rename(self.root / ('previous-' + target))
            self.retain()
            out = self.root / target
            with patch.object(project_site, 'render', side_effect=AssertionError('regenerated')):
                if target == 'behavior':
                    self.assertEqual(recovery.restore(self.artifact, self.pin, out), self.receipt)
                else:
                    with redirect_stdout(StringIO()):
                        recovery.main(['--artifact', str(self.artifact), '--expected', self.pin, '--out', str(out)])
            self.assertEqual({p.relative_to(out).as_posix(): p.read_bytes()
                              for p in out.rglob('*') if p.is_file()}, files)

    def test_independent_pin_and_complete_receipt_required(self):
        with self.assertRaises(ValueError):
            recovery.restore(self.artifact, 'b' * 64, self.out)
        for change in (dict(files={}), dict(checked_at='tomorrow'), dict(base='http://example.org/'),
                       dict(manifest_sha256='a' * 64), dict(schema='old'), dict(extra=True)):
            self.record.write_bytes(encode(dict(self.receipt, **change)))
            self.reject()
        self.record.unlink()
        self.reject()

    def test_partial_changed_or_unexpected_tree_leaves_no_output(self):
        leaf = self.site / 'sample' / 'report.json'
        leaf.write_bytes(b'changed')
        self.reject()
        leaf.unlink()
        self.reject()
        self.retain()
        extra = self.site / 'other'
        extra.mkdir()
        self.reject()
        extra.rmdir()
        (self.artifact / 'unexpected').touch()
        self.reject()
        (self.artifact / 'unexpected').unlink()
        (self.site / '.nojekyll').unlink()
        self.reject()
        self.assertEqual(list(self.root.iterdir()), [self.artifact])

    def test_even_identical_linked_files_and_special_files_are_rejected(self):
        leaf = self.site / 'index.html'
        other = self.root / 'real.html'
        leaf.rename(other)
        leaf.symlink_to(other)
        self.reject()
        leaf.unlink()
        leaf.hardlink_to(other)
        self.reject()
        leaf.unlink()
        os.mkfifo(leaf)
        self.reject()
        leaf.unlink()
        other.rename(leaf)
        (self.site / 'sample').rename(self.root / 'sample')
        (self.site / 'sample').symlink_to(self.root / 'sample')
        self.reject()

    def test_invalid_catalog_fails_even_with_consistent_receipt_and_pin(self):
        catalog = decode(self.files['catalog.json'])
        catalog['projects']['sample']['files']['index.html']['path'] = '../index.html'
        for invalid in (catalog, {}, dict(schema=project_site.FORMAT, projects={})):
            self.files['catalog.json'] = encode(invalid)
            self.retain()
            self.reject()

    def test_refuse_overwrite_links_and_output_inside_retained_tree(self):
        self.out.mkdir()
        alias = self.root / 'alias'
        alias.symlink_to(self.out)
        for dest in (self.out, self.artifact / 'new', alias, alias / 'new'):
            with self.assertRaises(ValueError):
                recovery.restore(self.artifact, self.pin, dest)
        self.assertEqual(list(self.out.iterdir()), [])
