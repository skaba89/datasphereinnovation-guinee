"""Synthetic filesystem integration only; never access installed registry."""
import os
import tempfile
import unittest
from pathlib import Path
from rec_transaction_journal import canonical,digest
from rec_registry_reader import sha,decode
from rec_operational_journal_contract import prepare,propose
from rec_operational_journal_storage import Storage
from rec_operational_commit_review import review

class PointerCommitFixtureTests(unittest.TestCase):
    def test_converged_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,
                rehearsal_head='d'*64,evidence_sha256='e'*64)
            with Storage(root,owner=os.getuid()) as storage:
                storage.create(r)
                for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                    r=storage.advance(transaction_id=r['transaction_id'],expected_head=r['head'],
                        state=state,evidence_sha256='1'*64)
                old=dict(schema_version=1,environment='REC',active_release=r['source'],
                         previous_release=None,production_authorized=False)
                new=dict(old,active_release=r['target'],previous_release=r['source'])
                active=root/'active.json'
                active.write_bytes(canonical(old))
                active.chmod(0o600)
                common=dict(status='PASS',journal_head=r['head'],operational_permit=False,
                            production_authorized=False,activation_executed=False)
                runtime=dict(common,scope='operational_target_runtime_observation',
                             transaction_id=r['transaction_id'],target_generation_sha256='2'*64)
                protected=dict(common,scope='operational_protected_postcheck',
                    target_generation_sha256='2'*64,baseline_sha256='1'*64,observations_sha256='3'*64)
                pointer=dict(common,scope='operational_pointer_plan_only',registry_modified=False,
                    post_report_sha256=digest(runtime),proposed_pointer=new,
                    proposed_pointer_sha256=digest(new),expected_pointer_sha256=sha(active.read_bytes()))
                proof=review(r,runtime,protected,pointer,expected_head=r['head'],expected_baseline_sha256='1'*64)
                self.assertEqual(proof['status'],'PASS')
                self.assertFalse(proof['commit_authorized'])
                temp=root/'.pointer'
                with temp.open('xb') as stream:
                    os.fchmod(stream.fileno(),0o600)
                    stream.write(canonical(new))
                    stream.flush()
                    os.fsync(stream.fileno())
                self.assertEqual(sha(active.read_bytes()),pointer['expected_pointer_sha256'])
                os.replace(temp,active)
                fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                self.assertEqual(decode(active.read_bytes()),new)
                updated=storage.advance(transaction_id=r['transaction_id'],expected_head=r['head'],
                    state='COMMITTED',evidence_sha256=proof['convergence_sha256'])
                self.assertEqual(updated['events'][-1]['state'],'COMMITTED')
                self.assertFalse(updated['activation_executed'])
