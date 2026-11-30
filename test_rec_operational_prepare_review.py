import unittest
from rec_transaction_journal import digest
from rec_operational_journal_contract import validate
from rec_operational_prepare_review import review

class PrepareReviewTests(unittest.TestCase):
    def setUp(self):
        self.b=dict(transaction_id='a'*32,source='b'*40,target='c'*40,image_id='sha256:'+'d'*64,
            config_sha256='e'*64,backup_sha256='f'*64,evidence_sha256='1'*64,journal_head='2'*64,
            nonce='3'*64,rehearsal_approval_sha256='4'*64,protected_inventory_sha256='5'*64,
            qualification_sha256='6'*64,source_container_id='7'*64,source_generation_sha256='8'*64)
        self.s=dict(status='PASS',scope='caller_locked_operational_signature_review',
                    transaction_id=self.b['transaction_id'],journal_head=self.b['journal_head'],
                    bindings_sha256=digest(self.b),operational_permit=False,
                    production_authorized=False,activation_executed=False,nonce_consumed=False)
    def check(self):
        r=review(self.b,self.s,expected=self.b.copy())
        self.assertFalse(r['operational_permit'])
        return r
    def test_nominal(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(validate(r['record']),'PREPARED')
        self.assertTrue(r['independent_restore_required'])
    def test_changed_binding(self):
        self.b['backup_sha256']='0'*64
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_consumed(self):
        self.s['nonce_consumed']=True
        self.assertEqual(self.check()['status'],'BLOCKED')
