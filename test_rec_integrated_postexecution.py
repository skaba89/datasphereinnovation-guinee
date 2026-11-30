import unittest
from unittest.mock import Mock,patch
from rec_integrated_postexecution import review

class IntegratedPostexecutionTests(unittest.TestCase):
    def test_changed_observation_blocks(self):
        s=Mock()
        s.read.return_value={}
        h='a'*64
        p=dict(status='PASS',journal_head=h)
        args=dict(expected_head=h,expected_baseline_sha256=h,expected_pointer_sha256=h)
        with patch('rec_integrated_postexecution.protected',return_value=p),patch('rec_integrated_postexecution.readiness',side_effect=[dict(p,generation='first'),dict(p,generation='second')]):
            self.assertEqual(review(s,Mock(),{},b'config',**args)['status'],'BLOCKED')
