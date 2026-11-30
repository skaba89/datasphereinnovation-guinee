import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_transaction_journal import digest
from rec_activation_consumption_binding import review

class ActivationBindingTests(unittest.TestCase):
    def test_expired_second_check(self):
        e=dict(transaction_id='a'*32,source='b'*40,target='c'*40,journal_head='d'*64,protected_inventory_sha256='e'*64)
        proof={'status':'PASS'}
        r=prepare(transaction_id=e['transaction_id'],source=e['source'],target=e['target'],rehearsal_head=e['journal_head'],evidence_sha256=digest(e))
        r=propose(r,expected_head=r['head'],state='AUTHORIZED',evidence_sha256=digest(proof))
        r=propose(r,expected_head=r['head'],state='ACTIVATING',evidence_sha256=e['protected_inventory_sha256'])
        s=Mock()
        s.read.return_value=r
        args=dict(approved_pin='',rehearsal_pin='',expected=e,expected_head=r['head'])
        with patch('rec_activation_consumption_binding.observe',return_value=proof),patch('rec_activation_consumption_binding.verify',side_effect=[{'status':'PASS'},{'status':'FAIL'}]):
            self.assertEqual(review(s,None,{},b'',**args)['status'],'BLOCKED')
        with patch('rec_activation_consumption_binding.observe',return_value=proof),patch('rec_activation_consumption_binding.verify',return_value={'status':'PASS'}):
            self.assertEqual(review(s,None,{},b'',**args)['status'],'PASS')
