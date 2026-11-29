"""Exercise the actual durable journal and lock in disposable directories."""
import os
import tempfile
import unittest
from pathlib import Path
from rec_registry_cli import exclusive_lock
from rec_transaction_journal import Journal, digest, validate

class PromotionJournalRealLockTests(unittest.TestCase):
    def test_stale_head_cannot_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            lock=root/'global.lock'
            lock.touch(mode=0o600)
            owner=os.getuid()
            with exclusive_lock(lock,owner), Journal(root,owner) as j:
                record=j.prepare('a'*40,'b'*40,digest({'fixture':True}))
                for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING'):
                    record=j.advance(record['transaction_id'],record['head'],state,digest({'state':state}))
                with self.assertRaises(BlockingIOError):
                    with exclusive_lock(lock,owner):
                        self.fail('unexpected second lock')
                before=(root/'transaction.json').read_bytes()
                with self.assertRaises(ValueError):
                    j.advance(record['transaction_id'],'0'*64,'COMMITTED',digest({'fixture':True}))
                self.assertEqual((root/'transaction.json').read_bytes(),before)
                committed=j.advance(record['transaction_id'],record['head'],'COMMITTED',digest({'fixture':True}))
                self.assertEqual(validate(committed),'COMMITTED')
                with self.assertRaises(ValueError):
                    j.advance(record['transaction_id'],record['head'],'COMMITTED',digest({'fixture':True}))
            with exclusive_lock(lock,owner), Journal(root,owner) as j:
                self.assertEqual(j.read(),committed)
                self.assertFalse(j.read()['production_authorized'])
