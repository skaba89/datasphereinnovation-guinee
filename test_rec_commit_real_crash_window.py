import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rec_registry_reader import Registry,sha
from rec_transaction_journal import canonical,digest
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_commit_orchestration_fixture import exercise

class RealCrashWindowTests(unittest.TestCase):
    def test_no_retry_after_pointer_persisted(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            j,g=root/'j',root/'g'
            j.mkdir(mode=0o700)
            g.mkdir(mode=0o700)
            with Storage(j,owner=os.getuid()) as s,Registry(g,owner=os.getuid()) as reg:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                old=dict(schema_version=1,environment='REC',active_release=r['source'],previous_release=None,production_authorized=False)
                new=dict(old,active_release=r['target'],previous_release=r['source'])
                p=g/'active.json'
                p.write_bytes(canonical(old))
                p.chmod(0o600)
                h=sha(canonical(old))
                post=dict(status='PASS',scope='integrated_operational_postcheck',journal_head=r['head'],commit_authorized=False,operational_permit=False,production_authorized=False,activation_executed=False,convergence_sha256='1'*64,pointer_plan=dict(expected_pointer_sha256=h,proposed_pointer=new,proposed_pointer_sha256=digest(new),journal_head=r['head']))
                args=dict(expected_head=r['head'],expected_pointer_sha256=h,expected_business_sha256='2'*64)
                with patch('rec_commit_orchestration_fixture.close',side_effect=OSError('interrupted')):
                    self.assertEqual(exercise(s,reg,post,**args)['status'],'BLOCKED')
                self.assertEqual(reg.active()[0],new)
                self.assertEqual(validate(s.read()),'VERIFYING')
                self.assertEqual(exercise(s,reg,post,**args)['status'],'BLOCKED')
