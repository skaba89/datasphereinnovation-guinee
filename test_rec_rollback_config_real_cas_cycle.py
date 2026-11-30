import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_config_cas_integration import install as forward
from rec_rollback_config_cas import install as reverse
from rec_registry_reader import sha

class ConfigCycleTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'compose.rec.approved.json'
            p.write_bytes(b'old')
            p.chmod(0o600)
            r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
            for state in ('AUTHORIZED','ACTIVATING'):
                r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
            s,reg=Mock(),Mock()
            s.read.return_value=r
            reg.active.return_value=({'active_release':r['source']},b'pointer')
            reg.release.side_effect=lambda key: ({'release_id':key},b'old' if key==r['source'] else b'new')
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
            try:
                args=dict(expected_head=r['head'],expected_source_sha256=sha(b'old'),expected_target_sha256=sha(b'new'),owner=os.getuid())
                with patch('rec_config_cas_integration.review',return_value={'status':'PASS'}):
                    self.assertEqual(forward(s,reg,fd,**args)['status'],'PASS')
                self.assertEqual(p.read_bytes(),b'new')
                r=propose(r,expected_head=r['head'],state='ROLLBACK_REQUIRED',evidence_sha256='f'*64)
                s.read.return_value=r
                args['expected_head']=r['head']
                with patch('rec_rollback_config_cas.review',return_value={'status':'PASS'}):
                    self.assertEqual(reverse(s,reg,fd,**args)['status'],'PASS')
                    self.assertEqual(reverse(s,reg,fd,**args)['status'],'BLOCKED')
                self.assertEqual(p.read_bytes(),b'old')
                self.assertEqual(p.stat().st_mode&0o777,0o600)
            finally:
                os.close(fd)
