import unittest
from unittest.mock import Mock,patch
from rec_integrated_preexecution import review

class IntegratedPreexecutionTests(unittest.TestCase):
    def test_expired_second_check(self):
        s=Mock()
        s.read.return_value={}
        h='a'*64
        p=dict(status='PASS',journal_head=h)
        args=dict(approved_pin='',rehearsal_pin='',expected=dict(source_generation_sha256=h,config_sha256=h),expected_head=h)
        with patch('rec_integrated_preexecution.read_private',return_value=b'config'),patch('rec_integrated_preexecution.authorization',side_effect=[p,{'status':'BLOCKED'}]),patch('rec_integrated_preexecution.prerequisites',return_value=p):
            self.assertEqual(review(s,Mock(),0,None,{},b'',**args)['status'],'BLOCKED')
