import unittest
from unittest.mock import Mock,patch
from rec_integrated_postexecution import review

class PostexecutionFailureTests(unittest.TestCase):
    def test_missing_proof(self):
        s=Mock()
        s.read.return_value={}
        h='a'*64
        p=dict(status='PASS',journal_head=h)
        for a,b in (({'status':'BLOCKED'},p),(p,{'status':'BLOCKED'}),(p,dict(p,journal_head='b'*64))):
            with self.subTest(a=a,b=b),patch('rec_integrated_postexecution.protected',return_value=a),patch('rec_integrated_postexecution.readiness',return_value=b):
                r=review(s,Mock(),{},b'config',expected_head=h,expected_baseline_sha256=h,expected_pointer_sha256=h)
                self.assertEqual(r['status'],'BLOCKED')
                self.assertFalse(r['commit_authorized'])
