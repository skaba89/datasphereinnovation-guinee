import unittest
from unittest.mock import Mock,patch
from rec_operational_journal_contract import prepare,propose
from rec_commit_orchestration_fixture import exercise

class CommitInterruptionTests(unittest.TestCase):
    def test_pointer_success_closure_failure(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        s=Mock()
        s.read.return_value=r
        with patch('rec_commit_orchestration_fixture.install',return_value={'status':'PASS'}) as install,patch('rec_commit_orchestration_fixture.close',side_effect=OSError('fsync')) as close:
            out=exercise(s,Mock(),{'convergence_sha256':'1'*64},expected_head=r['head'],expected_pointer_sha256='2'*64,expected_business_sha256='3'*64)
            self.assertEqual(out['status'],'BLOCKED')
            self.assertTrue(out['manual_review_required'])
            install.assert_called_once()
            close.assert_called_once()
