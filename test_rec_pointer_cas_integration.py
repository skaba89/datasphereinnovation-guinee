import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from rec_registry_reader import Registry,sha
from rec_transaction_journal import canonical,digest
from rec_operational_journal_contract import prepare,propose
from rec_pointer_cas_integration import install

class PointerCASIntegrationTests(unittest.TestCase):
    def test_fixture(self):
        with tempfile.TemporaryDirectory() as folder:
            r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
            for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
            old=dict(schema_version=1,environment='REC',active_release=r['source'],previous_release=None,production_authorized=False)
            new=dict(old,active_release=r['target'],previous_release=r['source'])
            p=Path(folder)/'active.json'
            p.write_bytes(canonical(old))
            p.chmod(0o600)
            h=sha(p.read_bytes())
            post=dict(status='PASS',scope='integrated_operational_postcheck',journal_head=r['head'],
                convergence_sha256='1'*64,operational_permit=False,production_authorized=False,activation_executed=False,commit_authorized=False,
                pointer_plan=dict(expected_pointer_sha256=h,proposed_pointer=new,proposed_pointer_sha256=digest(new),journal_head=r['head']))
            s=Mock()
            s.read.return_value=r
            with Registry(folder,owner=os.getuid()) as reg:
                args=dict(expected_head=r['head'],expected_pointer_sha256=h,expected_convergence_sha256='1'*64)
                self.assertEqual(install(s,reg,post,**dict(args,expected_convergence_sha256='0'*64))['status'],'BLOCKED')
                self.assertEqual(reg.active()[0],old)
                result=install(s,reg,post,**args)
                self.assertEqual(result['status'],'PASS')
                self.assertTrue(result['manual_review_required'])
                self.assertFalse(result['operational_permit'])
                self.assertEqual(reg.active()[0],new)
                self.assertEqual(s.read(),r)
