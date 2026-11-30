import unittest
from unittest.mock import patch
from rec_independent_restore_comparison import review

class RestoreFingerprintDriftTests(unittest.TestCase):
    def test_drift_after_content_check(self):
        a,b='a'*64,'b'*64
        proof=dict(status='PASS',row_content_verified=True,row_count=1)
        with patch('rec_independent_restore_comparison.fingerprint',side_effect=[a,b,a,'c'*64]),patch('rec_independent_restore_comparison.content',return_value=proof):
            result=review('source','target',expected_source_sha256=a,expected_target_sha256=b)
        self.assertEqual(result['status'],'BLOCKED')
        self.assertFalse(result['archive_provenance_verified'])
        self.assertFalse(result['operational_permit'])
