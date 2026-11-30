"""Actual file replacement and read-only recovery classification in a fixture."""
import os
import tempfile
import unittest
from pathlib import Path
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare
from rec_operational_pointer_recovery import review
from rec_transaction_journal import canonical
from rec_registry_reader import sha,decode

class PointerCrashBoundaryTests(unittest.TestCase):
    def test_interruption_after_replace_before_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with Storage(root,owner=os.getuid()) as storage:
                r=storage.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,
                    rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                    r=storage.advance(transaction_id=r['transaction_id'],expected_head=r['head'],
                        state=state,evidence_sha256='f'*64)
                active=root/'active.json'
                old=dict(schema_version=1,environment='REC',active_release=r['source'],
                         previous_release=None,production_authorized=False)
                new=dict(old,active_release=r['target'],previous_release=r['source'])
                active.write_bytes(canonical(old))
                active.chmod(0o600)
                temp=root/'.pending'
                with temp.open('xb') as f:
                    os.fchmod(f.fileno(),0o600)
                    f.write(canonical(new))
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temp,active)
                fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            # Reopen storage as a new process would after an interrupted commit.
            with Storage(root,owner=os.getuid()) as storage:
                raw=active.read_bytes()
                current=storage.read()
                result=review(current,decode(raw),raw,expected_head=r['head'],expected_pointer_sha256=sha(raw))
                self.assertEqual(result['action'],'REVIEW_POINTER_REPLACED_BEFORE_COMMIT')
                self.assertEqual(result['status'],'BLOCKED')
                self.assertFalse(result['automatic_resume'])
                self.assertEqual(storage.read(),r)
                self.assertEqual(active.read_bytes(),canonical(new))
