import os
import tempfile
import unittest
from pathlib import Path
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_operational_commit_boundary import close
from rec_registry_reader import Registry,sha
from rec_transaction_journal import canonical

class CommitRealStorageTests(unittest.TestCase):
    def test_commit_and_replay_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            with Storage(root,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                pointer=dict(schema_version=1,environment='REC',active_release=r['target'],previous_release=r['source'],production_authorized=False)
                raw=canonical(pointer)
                p=root/'active.json'
                p.write_bytes(raw)
                p.chmod(0o600)
                flags=dict(operational_permit=False,production_authorized=False,activation_executed=False)
                post=dict(status='PASS',scope='integrated_operational_postcheck',journal_head=r['head'],commit_authorized=False,pointer_plan=dict(proposed_pointer=pointer),**flags)
                persisted=dict(status='PASS',scope='pointer_persistence_only',pointer_sha256=sha(raw),**flags)
                with Registry(root,owner=os.getuid()) as reg:
                    args=dict(expected_head=r['head'],expected_business_sha256='1'*64)
                    out=close(s,reg,post,persisted,**args)
                    self.assertEqual(out['status'],'PASS')
                    self.assertEqual(validate(s.read()),'COMMITTED')
                    self.assertFalse(out['operational_permit'])
                    self.assertEqual(close(s,reg,post,persisted,**args)['status'],'BLOCKED')
                    self.assertEqual(reg.active()[1],raw)
