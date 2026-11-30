import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_rollback_terminal_boundary import close
from rec_registry_reader import sha

class RollbackTerminalStorageTests(unittest.TestCase):
    def test_close_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            p=root/'compose.rec.approved.json'
            p.write_bytes(b'config')
            p.chmod(0o600)
            with Storage(root,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING','ROLLBACK_REQUIRED'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                reg=Mock()
                reg.active.return_value=({'active_release':r['source']},b'pointer')
                reg.release.return_value=({},b'config')
                args=dict(expected_head=r['head'],expected_baseline_sha256='f'*64,
                          expected_business_sha256='1'*64,expected_pointer_sha256=sha(b'pointer'),owner=os.getuid())
                with patch('rec_rollback_terminal_boundary.review',return_value=dict(status='PASS',source_generation_sha256='2'*64)),patch('rec_rollback_terminal_boundary.readiness',return_value={'status':'PASS'}):
                    out=close(s,reg,s.fd,{},**args)
                    self.assertEqual(out['status'],'PASS')
                    self.assertEqual(validate(s.read()),'ROLLED_BACK')
                    self.assertFalse(out['operational_permit'])
                    self.assertEqual(close(s,reg,s.fd,{},**args)['status'],'BLOCKED')
