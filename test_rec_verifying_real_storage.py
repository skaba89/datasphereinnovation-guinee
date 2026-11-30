import os
import tempfile
import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_verifying_boundary import advance
from rec_dynamic_alert_policy import RUNTIME

class VerifyingRealStorageTests(unittest.TestCase):
    def test_transition_once(self):
        with tempfile.TemporaryDirectory() as folder:
            with Storage(folder,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                reg=Mock()
                reg.active.return_value=({'active_release':r['source']},b'pointer')
                reg.release.return_value=({},b'config')
                args=dict(expected_head=r['head'],source_container_id='1'*64)
                with patch('rec_verifying_boundary.generation',return_value=('2'*64,'time')),patch('rec_verifying_boundary.preflight',return_value={'status':'PASS','checks':dict.fromkeys(RUNTIME,True)}),patch('rec_verifying_boundary.readiness',return_value={'status':'PASS'}):
                    out=advance(s,reg,b'config',**args)
                    self.assertEqual(out['status'],'PASS')
                    self.assertFalse(out['operational_permit'])
                    self.assertEqual(validate(s.read()),'VERIFYING')
                    self.assertEqual(advance(s,reg,b'config',**args)['status'],'BLOCKED')
