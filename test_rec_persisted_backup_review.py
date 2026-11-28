import os
import unittest
from unittest.mock import patch

import test_rec_fresh_backup_journal as fixtures
from rec_persisted_backup_review import review
from rec_transaction_journal import Journal


class PersistedBackupReviewTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.FreshBackupJournalTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        with patch('rec_fresh_backup_journal.capture',return_value=(self.f.raw,self.f.proof)):
            self.assertEqual(self.f.run_gate()['status'],'PASS')
        inner=self.f.f
        with Journal(inner.journal,inner.owner) as journal:
            self.record=journal.read()
        self.manifest=inner.f.active
        self.dest=self.f.dest

    def run_review(self,**kwargs):
        args=dict(expected_head=self.record['head'],owner=os.getuid())
        args.update(kwargs)
        result=review(self.record,self.f.root,self.manifest,**args)
        self.assertFalse(result['activation_executed'])
        self.assertFalse(result['independent_restore_verified'])
        return result

    def test_nominal_read_only(self):
        before={p.name:p.read_bytes() for p in self.dest.iterdir()}
        result=self.run_review()
        self.assertEqual(result['status'],'PASS')
        self.assertTrue(result['archive_bytes_verified'])
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.dest.iterdir()})

    def test_modified_archive(self):
        (self.dest/'archive.dsigbak').write_bytes(b'changed')
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_modified_receipt(self):
        (self.dest/'receipt.json').write_text('{}')
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_modified_provenance(self):
        (self.dest/'provenance.json').write_text('{}')
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_stale_head(self):
        self.assertEqual(self.run_review(expected_head='0'*64)['status'],'BLOCKED')

    def test_insecure_permissions(self):
        (self.dest/'archive.dsigbak').chmod(0o644)
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_missing_file(self):
        (self.dest/'receipt.json').unlink()
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_extra_file(self):
        (self.dest/'extra').touch()
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_symlink_archive(self):
        archive=self.dest/'archive.dsigbak'
        target=self.f.root/'outside'
        archive.rename(target)
        archive.symlink_to(target)
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_hardlink_archive(self):
        os.link(self.dest/'archive.dsigbak',self.f.root/'outside')
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_wrong_source(self):
        self.manifest=dict(self.manifest,release_id='0'*40)
        self.assertEqual(self.run_review()['status'],'BLOCKED')
