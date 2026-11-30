import unittest
from unittest.mock import Mock,patch
from rec_integrated_preexecution import review

class PreexecutionDriftTests(unittest.TestCase):
    def test_configuration_changes(self):
        s=Mock()
        s.read.return_value={}
        h='a'*64
        proof=dict(status='PASS',journal_head=h)
        args=dict(approved_pin='',rehearsal_pin='',expected=dict(source_generation_sha256=h,config_sha256=h),expected_head=h)
        with patch('rec_integrated_preexecution.read_private',side_effect=[b'first',b'second']),patch('rec_integrated_preexecution.authorization',return_value=proof),patch('rec_integrated_preexecution.prerequisites',return_value=proof):
            result=review(s,Mock(),0,None,{},b'',**args)
            self.assertEqual(result['status'],'BLOCKED')
            self.assertFalse(result['operational_permit'])
