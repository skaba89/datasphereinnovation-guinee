import unittest
from unittest.mock import Mock
from rec_operational_journal_contract import prepare,propose
from rec_operational_commit_boundary import close
from rec_transaction_journal import canonical
from rec_registry_reader import sha

class CommitBoundaryTests(unittest.TestCase):
    def test_wrong_pointer_blocks(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        s,reg=Mock(),Mock()
        s.read.return_value=r
        old=dict(active_release=r['source'],previous_release=None)
        new=dict(active_release=r['target'],previous_release=r['source'])
        reg.active.return_value=(old,canonical(old))
        flags=dict(operational_permit=False,production_authorized=False,activation_executed=False)
        post=dict(status='PASS',scope='integrated_operational_postcheck',journal_head=r['head'],commit_authorized=False,pointer_plan=dict(proposed_pointer=new),**flags)
        p=dict(status='PASS',scope='pointer_persistence_only',pointer_sha256=sha(canonical(new)),**flags)
        out=close(s,reg,post,p,expected_head=r['head'],expected_business_sha256='1'*64)
        self.assertEqual(out['status'],'BLOCKED')
        s.advance.assert_not_called()
