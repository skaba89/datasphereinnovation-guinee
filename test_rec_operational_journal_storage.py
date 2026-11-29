import os
import tempfile
import unittest
from pathlib import Path
from rec_operational_journal_contract import prepare,validate
from rec_operational_journal_storage import Storage,NAME

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
    def test_persistence_and_stale_cas(self):
        with Storage(self.root,owner=os.getuid()) as s:
            self.assertEqual(s.create(self.r),self.r)
            with self.assertRaises(FileExistsError):
                s.create(self.r)
            updated=s.advance(transaction_id=self.r['transaction_id'],expected_head=self.r['head'],state='AUTHORIZED',evidence_sha256='f'*64)
            with self.assertRaises(ValueError):
                s.advance(transaction_id=self.r['transaction_id'],expected_head=self.r['head'],state='AUTHORIZED',evidence_sha256='f'*64)
            self.assertEqual(s.read(),updated)
        with Storage(self.root,owner=os.getuid()) as s:
            self.assertEqual(validate(s.read()),'AUTHORIZED')
            self.assertFalse(s.read()['operational_permit'])
        self.assertEqual((self.root/NAME).stat().st_mode & 0o777,0o600)
        self.assertFalse((self.root/'transaction.json').exists())
    def test_symlink(self):
        target=self.root/'other'
        target.write_text('unchanged')
        (self.root/NAME).symlink_to(target)
        with Storage(self.root,owner=os.getuid()) as s:
            with self.assertRaises(OSError):
                s.read()
            with self.assertRaises(FileExistsError):
                s.create(self.r)
        self.assertEqual(target.read_text(),'unchanged')
    def test_wrong_permissions(self):
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            with Storage(self.root,owner=os.getuid()):
                pass
