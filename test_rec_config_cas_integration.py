import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from rec_registry_reader import sha
from rec_operational_journal_contract import prepare,propose
from rec_config_cas_integration import install

class ConfigCASIntegrationTests(unittest.TestCase):
    def test_fixture(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'compose.rec.approved.json'
            path.write_bytes(b'old')
            path.chmod(0o600)
            fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
            try:
                r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
                for state in ('AUTHORIZED','ACTIVATING'):
                    r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
                storage=Mock()
                storage.read.return_value=r
                registry=Mock()
                registry.active.return_value=({'active_release':r['source']},b'pointer')
                registry.release.side_effect=lambda key: ({'release_id':key},b'old' if key==r['source'] else b'new')
                args=dict(expected_head=r['head'],expected_source_sha256=sha(b'old'),expected_target_sha256=sha(b'new'),owner=os.getuid())
                with patch('rec_config_cas_integration.review',return_value={'status':'PASS'}):
                    self.assertEqual(install(storage,registry,fd,**dict(args,expected_target_sha256='0'*64))['status'],'BLOCKED')
                    self.assertEqual(path.read_bytes(),b'old')
                    result=install(storage,registry,fd,**args)
                    self.assertEqual(result['status'],'PASS')
                    self.assertFalse(result['operational_permit'])
                    self.assertEqual(path.read_bytes(),b'new')
            finally:
                os.close(fd)
