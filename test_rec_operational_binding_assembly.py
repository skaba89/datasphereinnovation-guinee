import unittest
from unittest.mock import patch
from rec_transaction_journal import digest
from rec_operational_binding_assembly import assemble

class BindingAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.receipt=dict(transaction_id='a'*32,source='b'*40,target='c'*40,container_id='1'*64,archive_sha256='2'*64)
        self.r=dict(transaction_id='a'*32,source='b'*40,target='c'*40,head='3'*64,events=[
            dict(evidence_sha256='4'*64),dict(evidence_sha256=digest(self.receipt)),dict(evidence_sha256='5'*64)])
        self.target=dict(release_id='c'*40,image_id='sha256:'+'6'*64,configuration_sha256='7'*64)
        flags=dict(operational_permit=False,production_authorized=False,activation_executed=False)
        self.source=dict(status='PASS',scope='operational_source_measurement',transaction_id='a'*32,journal_head='3'*64,
            source_container_id='1'*64,source_generation_sha256='8'*64,protected_inventory_sha256='9'*64,**flags)
        self.history=dict(status='PASS',scope='historical_rehearsal_approval_review',
            checks=dict.fromkeys(('journal','receipt','envelope','signature','consumed'),True),**flags)
    def run_check(self):
        with patch('rec_operational_binding_assembly.validate',return_value='AUTHORIZED'):
            r=assemble(self.r,self.target,self.receipt,self.source,self.history,qualification_sha256='e'*64,nonce='f'*64)
        self.assertFalse(r['operational_permit'])
        return r
    def test_nominal(self):
        r=self.run_check()
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(r['bindings']['backup_sha256'],'2'*64)
        self.assertTrue(r['independent_verification_required'])
    def test_receipt_changed(self):
        self.receipt['archive_sha256']='0'*64
        self.assertEqual(self.run_check()['status'],'BLOCKED')
    def test_source_changed(self):
        self.source['source_container_id']='0'*64
        self.assertEqual(self.run_check()['status'],'BLOCKED')
    def test_historical_rejected(self):
        self.history['checks']['consumed']=False
        self.assertEqual(self.run_check()['status'],'BLOCKED')
