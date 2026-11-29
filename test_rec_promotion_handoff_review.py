import unittest
from unittest.mock import patch
from rec_promotion_handoff_review import review

class PromotionHandoffTests(unittest.TestCase):
    def scenario(self,change=None):
        record=dict(head='h',transaction_id='t')
        report=dict(status='PASS',scope='locked_postactivation_review',transaction_id='t',journal_head='h',evidence_sha256='a'*64,operational_permit=False,production_authorized=False,activation_executed=False,lock_retained=False,volume_data_integrity_verified=False)
        report.update(change or {})
        with patch('rec_promotion_handoff_review.exclusive_lock'), patch('rec_promotion_handoff_review.Registry'), patch('rec_promotion_handoff_review.Journal') as j, patch('rec_promotion_handoff_review.validate',return_value='VERIFYING'), patch('rec_promotion_handoff_review.pointer_plan',return_value={'status':'PASS','proposed_pointer_sha256':'b'*64}) as plan:
            j.return_value.__enter__.return_value.read.return_value=record
            r=review(registry='r',lock='l',journal='j',expected_head='h',expected_pointer_sha256='c'*64,post_report=report)
            if change:
                plan.assert_not_called()
            return r
    def test_valid_handoff(self):
        r=self.scenario()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['operational_permit'])
    def test_wrong_transaction(self):
        self.assertEqual(self.scenario({'transaction_id':'other'})['status'],'BLOCKED')
    def test_wrong_scope(self):
        self.assertEqual(self.scenario({'scope':'synthetic'})['status'],'BLOCKED')
    def test_claimed_permission(self):
        self.assertEqual(self.scenario({'operational_permit':True})['status'],'BLOCKED')
