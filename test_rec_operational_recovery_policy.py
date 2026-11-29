import unittest
from rec_operational_recovery_policy import classify

class OperationalRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.o=dict(environment='REC',source='a'*40,target='b'*40,pointer='a'*40,runtime='a'*40,
                    stage='PREPARED',ledger='unused',prod_locked=True,volume_preserved=True,journal_head='c'*64)
    def check(self,action,**changes):
        r=classify(dict(self.o,**changes),expected_head='c'*64)
        self.assertEqual(r['action'],action)
        self.assertEqual(r['status'],'BLOCKED')
        for k in ('automatic_resume','operational_permit','activation_executed','rollback_executed','data_restore_authorized','production_authorized'):
            self.assertIs(r[k],False)
    def test_prepared(self):
        self.check('REVIEW_ABORT_OR_NEW_AUTHORIZATION')
    def test_consumed(self):
        self.check('REVIEW_ABORT_NO_REPLAY',stage='AUTHORIZED',ledger='consumed')
    def test_interrupted_target(self):
        self.check('REVIEW_TARGET_OR_IMAGE_ONLY_ROLLBACK',stage='VERIFYING',ledger='consumed',runtime='b'*40)
    def test_committed(self):
        self.check('REVIEW_COMMITTED_EVIDENCE',stage='COMMITTED',ledger='consumed',pointer='b'*40,runtime='b'*40)
    def test_ambiguous(self):
        for changes in (dict(prod_locked=False),dict(volume_preserved=False),dict(environment='PROD'),dict(journal_head='d'*64),dict(runtime='d'*40),dict(ledger='unknown')):
            with self.subTest(changes=changes):
                self.check('MANUAL_REQUIRED',**changes)
