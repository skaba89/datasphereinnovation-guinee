import os
import tempfile
import unittest
from pathlib import Path
from rec_private_atomic_replace import replace
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare
from rec_operational_pointer_recovery import review
from rec_transaction_journal import canonical
from rec_registry_reader import sha,decode

class RecoveryCombinedTests(unittest.TestCase):
    def test_pointer_changed_journal_not_committed(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            with Storage(root,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                p=root/'active.json'
                old=canonical(dict(schema_version=1,environment='REC',active_release=r['source'],previous_release=None,production_authorized=False))
                new=canonical(dict(schema_version=1,environment='REC',active_release=r['target'],previous_release=r['source'],production_authorized=False))
                p.write_bytes(old)
                p.chmod(0o600)
                replace(s.fd,p.name,new,expected_sha256=sha(old),owner=os.getuid())
            with Storage(root,owner=os.getuid()) as s:
                out=review(s.read(),decode(new),p.read_bytes(),expected_head=r['head'],expected_pointer_sha256=sha(new))
                self.assertEqual(out['status'],'BLOCKED')
                self.assertEqual(out['action'],'REVIEW_POINTER_REPLACED_BEFORE_COMMIT')
                self.assertFalse(out['automatic_resume'])
