import unittest
from unittest.mock import Mock
from rec_operational_journal_contract import prepare,propose
from rec_operational_pointer_plan import review
from rec_registry_reader import sha

class OperationalPointerTests(unittest.TestCase):
    def setUp(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        self.r=r
        self.registry=Mock()
        self.registry.active.return_value=(dict(active_release=r['source']),b'pointer')
        self.registry.release.side_effect=lambda revision: (dict(image_id='sha256:'+revision[0]*64),b'config')
        self.report=dict(status='PASS',scope='operational_target_runtime_observation',transaction_id=r['transaction_id'],
                         journal_head=r['head'],image_id='sha256:'+'c'*64,container_id='1'*64,target_generation_sha256='2'*64,
                         runtime_report_sha256='3'*64,operational_permit=False,activation_executed=False,production_authorized=False)
    def run_review(self,**kwargs):
        args=dict(expected_head=self.r['head'],expected_pointer_sha256=sha(b'pointer'),post_report=self.report)
        args.update(kwargs)
        return review(self.registry,self.r,**args)
    def test_nominal(self):
        r=self.run_review()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['registry_modified'])
        self.assertEqual(r['proposed_pointer']['previous_release'],self.r['source'])
    def test_stale_pointer(self):
        self.assertEqual(self.run_review(expected_pointer_sha256='0'*64)['status'],'BLOCKED')
    def test_wrong_transaction(self):
        self.report['transaction_id']='0'*32
        self.assertEqual(self.run_review()['status'],'BLOCKED')
    def test_wrong_scope(self):
        self.report['scope']='observed_postactivation'
        self.assertEqual(self.run_review()['status'],'BLOCKED')
