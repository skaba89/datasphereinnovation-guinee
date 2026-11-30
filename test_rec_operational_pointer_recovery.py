import unittest
from rec_operational_journal_contract import prepare,propose
from rec_transaction_journal import canonical
from rec_registry_reader import sha
from rec_operational_pointer_recovery import review

class PointerRecoveryTests(unittest.TestCase):
    def setUp(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        self.r=r
        self.p=dict(schema_version=1,environment='REC',active_release=r['source'],previous_release=None,production_authorized=False)
    def check(self):
        raw=canonical(self.p)
        r=review(self.r,self.p,raw,expected_head=self.r['head'],expected_pointer_sha256=sha(raw))
        self.assertFalse(r['automatic_resume'])
        self.assertFalse(r['operational_permit'])
        return r
    def test_before_replace(self):
        self.assertEqual(self.check()['action'],'REVIEW_BEFORE_POINTER_REPLACEMENT')
    def test_interrupted_commit(self):
        self.p.update(active_release=self.r['target'],previous_release=self.r['source'])
        self.assertEqual(self.check()['action'],'REVIEW_POINTER_REPLACED_BEFORE_COMMIT')
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_committed(self):
        self.p.update(active_release=self.r['target'],previous_release=self.r['source'])
        self.r=propose(self.r,expected_head=self.r['head'],state='COMMITTED',evidence_sha256='f'*64)
        self.assertEqual(self.check()['status'],'PASS')
    def test_prod_rejected(self):
        self.p['production_authorized']=True
        self.assertEqual(self.check()['action'],'MANUAL_REQUIRED')
