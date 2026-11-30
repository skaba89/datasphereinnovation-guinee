import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_postcheck_readiness_integration import review

class ReadinessIntegrationTests(unittest.TestCase):
    def test_generation_mismatch(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        s,reg=Mock(),Mock()
        s.read.return_value=r
        reg.release.return_value=({},b'config')
        runtime=dict(status='PASS',target_generation_sha256='1'*64)
        http=dict(status='PASS',generation_sha256='2'*64)
        with patch('rec_postcheck_readiness_integration.collect',return_value=runtime),patch('rec_postcheck_readiness_integration.readiness',return_value=http):
            self.assertEqual(review(s,reg,b'config',expected_head=r['head'])['status'],'BLOCKED')
            http['generation_sha256']='1'*64
            self.assertEqual(review(s,reg,b'config',expected_head=r['head'])['status'],'PASS')
