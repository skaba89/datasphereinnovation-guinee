import os
import tempfile
import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_transaction_journal import digest
from rec_activation_boundary import advance

class ActivationRealStorageTests(unittest.TestCase):
    def test_transition_once(self):
        b=dict(transaction_id='a'*32,source='b'*40,target='c'*40,protected_inventory_sha256='e'*64)
        with tempfile.TemporaryDirectory() as folder:
            with Storage(folder,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id=b['transaction_id'],source=b['source'],target=b['target'],rehearsal_head='d'*64,evidence_sha256=digest(b)))
                r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state='AUTHORIZED',evidence_sha256='f'*64)
                j=Mock()
                j.read.return_value=dict(transaction_id=b['transaction_id'],source=b['source'],target=b['target'],head='d'*64)
                args=dict(approved_pin='',rehearsal_pin='',expected=b,expected_head=r['head'])
                with patch('rec_activation_boundary.freshness',return_value={'status':'PASS'}),patch('rec_activation_boundary.inventory_review',return_value={'status':'PASS'}):
                    out=advance(s,j,{'release_id':b['source']},None,{},b'',**args)
                    self.assertEqual(out['status'],'PASS')
                    self.assertFalse(out['operational_permit'])
                    self.assertEqual(validate(s.read()),'ACTIVATING')
                    self.assertEqual(s.read()['events'][-1]['evidence_sha256'],b['protected_inventory_sha256'])
                    self.assertEqual(advance(s,j,{'release_id':b['source']},None,{},b'',**args)['status'],'BLOCKED')
