import os
import tempfile
import unittest
from pathlib import Path
from rec_registry_reader import Registry,sha
from rec_transaction_journal import canonical,digest
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_commit_orchestration_fixture import exercise

class DurableCommitCompositionTests(unittest.TestCase):
    def test_commit_and_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            journal=root/'journal'
            registry=root/'registry'
            journal.mkdir(mode=0o700)
            registry.mkdir(mode=0o700)
            with Storage(journal,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                old=dict(schema_version=1,environment='REC',active_release=r['source'],previous_release=None,production_authorized=False)
                new=dict(old,active_release=r['target'],previous_release=r['source'])
                p=registry/'active.json'
                p.write_bytes(canonical(old))
                p.chmod(0o600)
                post=dict(status='PASS',scope='integrated_operational_postcheck',journal_head=r['head'],commit_authorized=False,operational_permit=False,production_authorized=False,activation_executed=False,convergence_sha256='1'*64,pointer_plan=dict(expected_pointer_sha256=sha(canonical(old)),proposed_pointer=new,proposed_pointer_sha256=digest(new),journal_head=r['head']))
                args=dict(expected_head=r['head'],expected_pointer_sha256=sha(canonical(old)),expected_business_sha256='2'*64)
                with Registry(registry,owner=os.getuid()) as reg:
                    self.assertEqual(exercise(s,reg,post,**args)['status'],'PASS')
                    self.assertEqual(validate(s.read()),'COMMITTED')
                    self.assertEqual(reg.active()[0],new)
                    self.assertEqual(exercise(s,reg,post,**args)['status'],'BLOCKED')
