import unittest
from unittest.mock import Mock,patch
from rec_transaction_journal import digest
from rec_operational_journal_contract import prepare,propose
from rec_activation_boundary import advance

class ActivationBoundaryTests(unittest.TestCase):
    def test_expired_before_transition(self):
        b=dict(transaction_id='a'*32,source='b'*40,target='c'*40,protected_inventory_sha256='e'*64)
        r=prepare(transaction_id=b['transaction_id'],source=b['source'],target=b['target'],rehearsal_head='d'*64,evidence_sha256=digest(b))
        r=propose(r,expected_head=r['head'],state='AUTHORIZED',evidence_sha256='f'*64)
        s,j=Mock(),Mock()
        s.read.return_value=r
        j.read.return_value=dict(transaction_id=b['transaction_id'],source=b['source'],target=b['target'],head='d'*64)
        with patch('rec_activation_boundary.freshness',side_effect=[{'status':'PASS'},{'status':'BLOCKED'}]),patch('rec_activation_boundary.inventory_review',return_value={'status':'PASS'}):
            out=advance(s,j,{'release_id':b['source']},None,{},b'',approved_pin='',rehearsal_pin='',expected=b,expected_head=r['head'])
        self.assertEqual(out['status'],'BLOCKED')
        s.advance.assert_not_called()
        self.assertFalse(out['operational_permit'])
