import os
import tempfile
import unittest
from pathlib import Path

import test_rec_registry_reader as fixtures
from rec_transaction_journal import Journal
from rec_transaction_rollback import review
from rec_registry_cli import exclusive_lock


class TransactionRollbackTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.RegistryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f=self.fixture.fixture
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.lock=self.root/'global.lock'
        self.lock.touch(mode=0o600)
        self.directory=self.root/'journal'
        self.directory.mkdir(mode=0o700)
        self.pointer=(self.fixture.root/'active.json').read_bytes()
        self.observation=dict(scope='synthetic_rehearsal',environment='REC',
            release_id=self.f.b,image_id=self.f.candidate['image_id'],volume_name='dsig-rec_dsig-data',
            snapshot_sha256='a'*64,generation='b'*64,prod_locked=True,writes_quiesced=True)
        self.compatibility=dict(scope='synthetic_rehearsal',
            source_image_id=self.f.candidate['image_id'],target_image_id=self.f.active['image_id'],
            snapshot_sha256='a'*64,generation='b'*64,native_restore_verified=True,
            integrity_verified=True,foreign_keys_verified=True,business_read_write_verified=True,
            schema_compatible=True,current_snapshot_verified=True)

    def prepare(self, states):
        with Journal(self.directory,owner=os.getuid()) as log:
            record=log.prepare(self.f.a,self.f.b,'e'*64)
            for state in states:
                record=log.advance(record['transaction_id'],record['head'],state,'e'*64)
        self.recovery=dict(scope='synthetic_rehearsal',environment='REC',
            journal_head=record['head'],active_release=self.f.a,runtime_release=self.f.a,
            ledger_state='consumed',prod_locked=True)

    def run_review(self):
        result=review(registry=self.fixture.root,lock=self.lock,journal=self.directory,
                      observation=self.observation,compatibility=self.compatibility,
                      recovery_observation=self.recovery,owner=os.getuid())
        self.assertEqual((self.fixture.root/'active.json').read_bytes(),self.pointer)
        for flag in ('automatic_resume','activation_executed','rollback_executed',
                     'data_restore_executed','data_restore_authorized','startup_authorized',
                     'production_authorized','live_state_verified'):
            self.assertIs(result[flag],False)
        return result

    def test_rollback_after_activation_marker(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'))
        result=self.run_review()
        self.assertEqual(result['journal_state'],'ROLLED_BACK')
        self.assertEqual(result['status'],'PASS')

    def test_rollback_after_verification_marker(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING'))
        self.assertEqual(self.run_review()['journal_state'],'ROLLED_BACK')

    def test_incompatible_data_requires_manual_review(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'))
        self.compatibility['schema_compatible']=False
        result=self.run_review()
        self.assertEqual(result['journal_state'],'MANUAL_REQUIRED')
        self.assertEqual(result['status'],'BLOCKED')

    def test_stale_recovery_refused(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'))
        self.recovery['journal_head']='0'*64
        with self.assertRaises(ValueError):
            self.run_review()

    def test_unconsumed_approval_refused(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'))
        self.recovery['ledger_state']='unused'
        with self.assertRaises(ValueError):
            self.run_review()

    def test_wrong_state_refused(self):
        self.prepare(('BACKUP_VERIFIED',))
        with self.assertRaises(ValueError):
            self.run_review()

    def test_lock_contention(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'))
        with exclusive_lock(self.lock,os.getuid()):
            with self.assertRaises(BlockingIOError):
                self.run_review()

    def test_existing_rollback_marker(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED'))
        self.assertEqual(self.run_review()['journal_state'],'ROLLED_BACK')

    def test_second_rollback_refused(self):
        self.prepare(('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'))
        self.run_review()
        with self.assertRaises(ValueError):
            self.run_review()
