import os
import unittest
from unittest.mock import patch
import test_rec_persisted_backup_review as fixtures
from rec_unified_preactivation import review
from rec_transaction_journal import Journal
from rec_approval_replay import initialize,FILENAME
from rec_rehearsal_orchestrator import Rehearsal
import test_rec_rehearsal_orchestrator as approval_fixture
from rec_registry_reader import decode


class UnifiedPreactivationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.PersistedBackupReviewTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.inner=self.f.f.f
        self.signer=approval_fixture.RehearsalTests()
        self.signer.setUp()
        self.addCleanup(self.signer.doCleanups)
        self.signer.f=self.inner.f
        self.receipt=decode((self.f.dest/'receipt.json').read_bytes())
        self.signer.receipt=self.receipt
        self.ledger=self.inner.lock.parent/FILENAME
        initialize(self.ledger)
        self.signer.orch=Rehearsal(registry=self.inner.reg.root,lock=self.inner.lock,
            journal=self.inner.journal,ledger=self.ledger,owner=os.getuid())
        self.envelope=self.signer.envelope(self.f.record)
        self.record=self.signer.approve(self.envelope)

    def run_review(self,**overrides):
        f=self.inner
        args=dict(registry=f.reg.root,lock=f.lock,journal=f.journal,backup_root=self.f.f.root,
            ledger=self.ledger,transaction_id=self.record['transaction_id'],expected_head=self.record['head'],
            qualification=f.q,ci=f.ci,image=f.f.report,receipt=self.receipt,envelope=self.envelope,
            public_key=self.signer.public,approved_pin=self.signer.pin,
            canonical_path=f.canonical,owner=f.owner,invoke=f.runtime.invoke)
        args.update(overrides)
        result=review(**args)
        for flag in ('operational_permit','activation_authorized','activation_executed','lock_retained'):
            self.assertFalse(result[flag])
        return result

    def test_nominal(self):
        before=(self.inner.reg.root/'active.json').read_bytes()
        self.assertEqual(self.run_review()['status'],'PASS')
        self.assertEqual((self.inner.reg.root/'active.json').read_bytes(),before)
        with Journal(self.inner.journal,self.inner.owner) as log:
            self.assertEqual(log.read(),self.record)

    def test_tampered_backup(self):
        (self.f.dest/'archive.dsigbak').write_bytes(b'changed')
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_wrong_pin(self):
        self.assertEqual(self.run_review(approved_pin='0'*64)['status'],'BLOCKED')

    def test_changed_evidence(self):
        self.assertEqual(self.run_review(ci=b'{}')['status'],'BLOCKED')

    def test_restart(self):
        self.inner.runtime.rec['State']['StartedAt']='restart'
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_stale_head(self):
        self.assertEqual(self.run_review(expected_head='0'*64)['status'],'BLOCKED')

    def test_prod_running(self):
        self.inner.runtime.prod['State']['Status']='running'
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_approval_rechecked(self):
        with patch('rec_unified_preactivation.review_approval',side_effect=[{'status':'PASS'},{'status':'BLOCKED'}]):
            self.assertEqual(self.run_review()['status'],'BLOCKED')
