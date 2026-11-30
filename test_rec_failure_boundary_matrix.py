import os
import tempfile
import unittest
from rec_operational_journal_storage import Storage
from rec_operational_journal_contract import prepare,validate
from rec_failure_boundary import REASONS,record_failure

class FailureMatrixTests(unittest.TestCase):
    def test_all_reasons(self):
        for reason in sorted(REASONS):
            for requested in (False,True):
                with self.subTest(reason=reason,requested=requested),tempfile.TemporaryDirectory() as folder:
                    with Storage(folder,owner=os.getuid()) as s:
                        r=s.create(prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64))
                        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
                            r=s.advance(transaction_id=r['transaction_id'],expected_head=r['head'],state=state,evidence_sha256='f'*64)
                        expected='ROLLBACK_REQUIRED' if requested and reason not in ('pointer_ambiguous','configuration_ambiguous','protected_inventory_changed') else 'MANUAL_REQUIRED'
                        out=record_failure(s,expected_head=r['head'],reason=reason,observation_sha256='1'*64,rollback_review_requested=requested)
                        self.assertEqual(out['status'],'PASS')
                        self.assertEqual(validate(s.read()),expected)
                        self.assertFalse(out['automatic_retry'])
                        self.assertFalse(out['operational_permit'])
