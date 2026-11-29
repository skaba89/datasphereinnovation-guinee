import unittest
from unittest.mock import patch
from rec_postactivation_integrated_review import review

class IntegratedReviewTests(unittest.TestCase):
    def scenario(self, protected='PASS', changed=False):
        record=dict(head='h',transaction_id='t')
        r=dict(status='PASS',container_id='c')
        with patch('rec_postactivation_integrated_review.validate',return_value='VERIFYING'), patch('rec_postactivation_integrated_review.collect',side_effect=[r,dict(r,container_id='d') if changed else r]), patch('rec_postactivation_integrated_review.inventory_review',return_value=dict(status=protected,journal_head='h')):
            return review(record,{},b'',b'',{}, {}, {},expected_baseline_sha256='x')
    def test_integrated(self):
        r=self.scenario()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['volume_data_integrity_verified'])
    def test_inventory_failure(self):
        self.assertEqual(self.scenario('BLOCKED')['status'],'BLOCKED')
    def test_generation_changed(self):
        self.assertEqual(self.scenario(changed=True)['status'],'BLOCKED')
