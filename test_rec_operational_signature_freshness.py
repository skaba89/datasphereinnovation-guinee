import unittest
from unittest.mock import patch
from rec_operational_signature_freshness import review

class SignatureFreshnessTests(unittest.TestCase):
    def check(self,expired=False):
        with patch('rec_operational_signature_freshness.verify',side_effect=[{'status':'PASS'},{'status':'FAIL' if expired else 'PASS'}]),patch('rec_operational_signature_freshness.audit',return_value=dict(status='PASS',consumption_sha256='a'*64)):
            r=review(None,None,{},b'',approved_pin='',rehearsal_pin='',expected={},expected_head='b'*64)
        self.assertFalse(r['operational_permit'])
        return r
    def test_fresh(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_expired_during_review(self):
        self.assertEqual(self.check(expired=True)['status'],'BLOCKED')
