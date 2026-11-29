import os
import tempfile
import unittest
from pathlib import Path

from rec_transaction_journal import Journal
from rec_recovery_policy import decide


class RecoveryPolicyTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory=Path(temp.name)
        self.source,self.target,self.proof='a'*40,'b'*40,'c'*64

    def scenario(self,states,ledger='unused',**changes):
        with Journal(self.directory,owner=os.getuid()) as journal:
            record=journal.prepare(self.source,self.target,self.proof)
            for state in states:
                record=journal.advance(record['transaction_id'],record['head'],state,self.proof)
        observation=dict(scope='synthetic_rehearsal',environment='REC',
            journal_head=record['head'],active_release=self.source,
            runtime_release=self.source,ledger_state=ledger,prod_locked=True)
        observation.update(changes)
        result=decide(record,observation)
        for flag in ('automatic_resume','activation_executed','rollback_executed',
                     'data_restore_executed','data_restore_authorized','startup_authorized',
                     'production_authorized','live_state_verified'):
            self.assertIs(result[flag],False)
        return result

    def test_prepared(self):
        self.assertEqual(self.scenario([])['action'],'REVIEW_ABORT_OR_REVALIDATE')

    def test_consumed_before_journal_update(self):
        result=self.scenario(['BACKUP_VERIFIED'],ledger='consumed')
        self.assertEqual(result['action'],'REVIEW_ABORT_CONSUMED_APPROVAL')

    def test_authorized(self):
        result=self.scenario(['BACKUP_VERIFIED','AUTHORIZED'],ledger='consumed')
        self.assertEqual(result['action'],'REVIEW_ABORT_NO_REPLAY')

    def test_activation_interrupted(self):
        result=self.scenario(['BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'],ledger='consumed')
        self.assertEqual(result['action'],'REVIEW_ROLLBACK_EVIDENCE')
        self.assertEqual(result['status'],'BLOCKED')

    def test_verification_interrupted(self):
        result=self.scenario(['BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING'],ledger='consumed')
        self.assertEqual(result['action'],'REVIEW_ROLLBACK_EVIDENCE')

    def test_terminal(self):
        result=self.scenario(['BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING','COMMITTED'],ledger='consumed')
        self.assertEqual(result['action'],'ARCHIVE_REVIEW_REQUIRED')

    def test_pointer_changed(self):
        self.assertEqual(self.scenario([],active_release=self.target)['status'],'BLOCKED')

    def test_runtime_changed(self):
        self.assertEqual(self.scenario([],runtime_release=self.target)['status'],'BLOCKED')

    def test_prod_unlocked(self):
        self.assertEqual(self.scenario([],prod_locked=False)['status'],'BLOCKED')

    def test_unknown_ledger(self):
        self.assertEqual(self.scenario([],ledger='unknown')['status'],'BLOCKED')

    def test_stale_head(self):
        self.assertEqual(self.scenario([],journal_head='d'*64)['status'],'BLOCKED')

    def test_real_scope_refused(self):
        self.assertEqual(self.scenario([],scope='live')['status'],'BLOCKED')

    def test_authorized_without_consumption(self):
        self.assertEqual(self.scenario(['BACKUP_VERIFIED','AUTHORIZED'])['status'],'BLOCKED')

    def test_rollback_required_interruption(self):
        result=self.scenario(['BACKUP_VERIFIED','AUTHORIZED','ACTIVATING',
                              'VERIFYING','ROLLBACK_REQUIRED'],ledger='consumed')
        self.assertEqual(result['action'],'REVIEW_ROLLBACK_EVIDENCE')
        self.assertEqual(result['status'],'BLOCKED')

    def test_activation_with_unused_authorization(self):
        result=self.scenario(['BACKUP_VERIFIED','AUTHORIZED','ACTIVATING'])
        self.assertEqual(result['action'],'MANUAL_REQUIRED')
        self.assertEqual(result['status'],'BLOCKED')

    def test_verification_runtime_disagreement(self):
        result=self.scenario(['BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING'],
                             ledger='consumed',runtime_release=self.target)
        self.assertEqual(result['action'],'MANUAL_REQUIRED')
        self.assertEqual(result['status'],'BLOCKED')

    def test_wrong_environment(self):
        self.assertEqual(self.scenario([],environment='PROD')['status'],'BLOCKED')
