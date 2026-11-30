import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_rollback_preexecution_integration import review

class RollbackIntegrationTests(unittest.TestCase):
    def test_identity_drift(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        s,g=Mock(),Mock()
        s.read.return_value=r
        g.active.return_value=({'active_release':r['source']},b'p')
        g.release.return_value=({},b'config')
        p=dict(status='PASS')
        with patch('rec_rollback_preexecution_integration.read_private',return_value=b'config'),patch('rec_rollback_preexecution_integration.identity',side_effect=[p,{'status':'BLOCKED'}]),patch('rec_rollback_preexecution_integration.image',return_value=p),patch('rec_rollback_preexecution_integration.plan',return_value=p):
            self.assertEqual(review(s,g,0,expected_head=r['head'],expected_container_id='1'*64)['status'],'BLOCKED')
