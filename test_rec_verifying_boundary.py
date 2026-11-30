import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_verifying_boundary import advance

class VerifyingBoundaryTests(unittest.TestCase):
    def test_readiness_failure_blocks_transition(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        s,reg=Mock(),Mock()
        s.read.return_value=r
        reg.active.return_value=({'active_release':r['source']},b'pointer')
        reg.release.return_value=({},b'config')
        with patch('rec_verifying_boundary.generation',return_value=('2'*64,'time')),patch('rec_verifying_boundary.preflight',return_value={'status':'PASS'}),patch('rec_verifying_boundary.readiness',return_value={'status':'BLOCKED'}):
            out=advance(s,reg,b'config',expected_head=r['head'],source_container_id='1'*64)
        self.assertEqual(out['status'],'BLOCKED')
        s.advance.assert_not_called()
        self.assertFalse(out['operational_permit'])
