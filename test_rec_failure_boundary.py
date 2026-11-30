import os
import tempfile
import unittest
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare
from rec_failure_boundary import record_failure

class FailureBoundaryTests(unittest.TestCase):
    def test_ambiguity_requires_manual_review(self):
        with tempfile.TemporaryDirectory() as folder:
            with Storage(folder,owner=os.getuid()) as s:
                r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                for state in ('AUTHORIZED','ACTIVATING'):
                    r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                args=dict(expected_head=r['head'],reason='pointer_ambiguous',observation_sha256='1'*64,rollback_review_requested=True)
                out=record_failure(s,**args)
                self.assertEqual(out['state'],'MANUAL_REQUIRED')
                self.assertFalse(out['automatic_retry'])
                self.assertEqual(record_failure(s,**args)['status'],'BLOCKED')
