import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_operational_postcheck_integration import review

class PostcheckIntegrationTests(unittest.TestCase):
    def setUp(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        self.r=r
        self.storage=Mock()
        self.storage.read.return_value=r
        self.registry=Mock()
        self.registry.release.return_value=({},b'config')
    def check(self,changed=False,blocked=False):
        a={'status':'PASS'}
        b={'status':'PASS'}
        c={'status':'PASS'}
        with patch('rec_operational_postcheck_integration.collect',side_effect=[a,{'status':'BLOCKED'} if changed else a]),patch('rec_operational_postcheck_integration.protected_review',return_value=b),patch('rec_operational_postcheck_integration.pointer_review',return_value=c),patch('rec_operational_postcheck_integration.convergence',return_value=dict(status='BLOCKED' if blocked else 'PASS',convergence_sha256='1'*64)):
            r=review(self.storage,self.registry,{},b'config',expected_head=self.r['head'],
                     expected_baseline_sha256='f'*64,expected_pointer_sha256='2'*64)
        self.assertFalse(r['commit_authorized'])
        return r
    def test_stable(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_changed_runtime(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
    def test_failed_convergence(self):
        self.assertEqual(self.check(blocked=True)['status'],'BLOCKED')
