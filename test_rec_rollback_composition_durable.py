import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rec_registry_reader import Registry,sha
from rec_transaction_journal import canonical
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_rollback_pointer_cas import install
from rec_rollback_terminal_boundary import close

class DurableRollbackCompositionTests(unittest.TestCase):
    def test_reverse_pointer_and_close(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            j=root/'journal'
            g=root/'registry'
            j.mkdir(mode=0o700)
            g.mkdir(mode=0o700)
            with Storage(j,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING','VERIFYING','ROLLBACK_REQUIRED'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                old=dict(schema_version=1,environment='REC',active_release=r['source'],previous_release=None,production_authorized=False)
                new=dict(old,active_release=r['target'],previous_release=r['source'])
                p=g/'active.json'
                p.write_bytes(canonical(new))
                p.chmod(0o600)
                config=j/'compose.rec.approved.json'
                config.write_bytes(b'config')
                config.chmod(0o600)
                proof=dict(status='PASS',scope='rollback_postcheck_only',journal_head=r['head'],source_generation_sha256='1'*64,operational_permit=False,production_authorized=False,rollback_executed=False)
                with Registry(g,owner=os.getuid()) as reg:
                    out=install(s,reg,canonical(old),proof,expected_head=r['head'],expected_original_sha256=sha(canonical(old)),expected_current_sha256=sha(canonical(new)))
                    self.assertEqual(out['status'],'PASS')
                    with patch.object(reg,'release',return_value=({},b'config')),patch('rec_rollback_terminal_boundary.review',return_value=proof),patch('rec_rollback_terminal_boundary.readiness',return_value={'status':'PASS'}):
                        result=close(s,reg,s.fd,{},expected_head=r['head'],expected_baseline_sha256='f'*64,expected_business_sha256='2'*64,expected_pointer_sha256=sha(canonical(old)),owner=os.getuid())
                    self.assertEqual(result['status'],'PASS')
                    self.assertEqual(validate(s.read()),'ROLLED_BACK')
                    self.assertEqual(reg.active()[0],old)
