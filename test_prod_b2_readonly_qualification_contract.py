import hashlib
import unittest
from contextlib import nullcontext
from unittest.mock import Mock,patch
from prod_backup_slot_remote import verify_remote
import prod_b2_export as export

class B2ReadonlyQualificationTests(unittest.TestCase):
    def scenario(self,download):
        data=b'synthetic encrypted archive'
        remote=Mock()
        remote.bucket_info.return_value=dict(bucketName=export.BUCKET,bucketId='bucket123',bucketType='allPrivate',encryption='SSE-B2',lock_mode='compliance',lock_days=30)
        remote.read.return_value=download
        proof=dict(status='COMPLETE',cycle='2026-11-29T01',archive_sha256=hashlib.sha256(data).hexdigest(),head='h')
        with patch('prod_backup_slot_remote.guard.private_dir'), patch('prod_backup_slot_remote.guard.locked',return_value=nullcontext()), patch('prod_backup_slot_remote.journal.read',return_value=proof), patch('prod_backup_slot_remote.rehearsal.read_archive',return_value=data), patch('prod_backup_slot_remote.export.verify_archive'):
            args=dict(root='/fixture',now=None,public=None,pin=None,key=None,run_id='a'*32,bucket_id='bucket123',remote=remote,allow_create=False)
            try:
                return verify_remote(**args)
            finally:
                remote.create_only.assert_not_called()
    def test_existing_object_verified(self):
        r=self.scenario(b'synthetic encrypted archive')
        self.assertTrue(r['remote_verified'])
        self.assertFalse(r['uploaded'])
    def test_missing_object_refused(self):
        with self.assertRaisesRegex(ValueError,'anchored archive missing'):
            self.scenario(None)
    def test_changed_object_refused(self):
        with self.assertRaisesRegex(ValueError,'qualification digest mismatch'):
            self.scenario(b'changed')
