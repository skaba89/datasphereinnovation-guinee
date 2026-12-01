import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from rec_registry_reader import Registry,sha
from rec_transaction_journal import canonical
from rec_operational_journal_contract import prepare,propose
from rec_rollback_pointer_cas import install

class RollbackPointerTests(unittest.TestCase):
    def test_restore_exact_original(self):
        self.restore(canonical)

    def test_restore_installed_layout(self):
        self.restore(lambda v: (json.dumps(v,indent=2,sort_keys=True)+'\n').encode())

    def restore(self,encode):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING','ROLLBACK_REQUIRED'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        s=Mock()
        s.read.return_value=r
        old=dict(schema_version=1,environment='REC',active_release=r['source'],previous_release=None,production_authorized=False)
        new=dict(old,active_release=r['target'],previous_release=r['source'])
        a,b=encode(old),canonical(new)
        post=dict(status='PASS',scope='rollback_postcheck_only',journal_head=r['head'],source_generation_sha256='1'*64,operational_permit=False,production_authorized=False,rollback_executed=False)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'active.json'
            p.write_bytes(b)
            p.chmod(0o600)
            with Registry(folder,owner=os.getuid()) as reg:
                args=dict(expected_head=r['head'],expected_original_sha256=sha(a),expected_current_sha256=sha(b))
                self.assertEqual(install(s,reg,a,post,**args)['status'],'PASS')
                self.assertEqual(p.read_bytes(),a)
                self.assertEqual(install(s,reg,a,post,**args)['status'],'BLOCKED')
