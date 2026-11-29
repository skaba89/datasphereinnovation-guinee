import unittest
from unittest.mock import patch
from rec_recovery_runtime_position import review

class RecoveryRuntimePositionTests(unittest.TestCase):
    def test_lock_busy(self):
        with patch('rec_recovery_runtime_position.exclusive_lock',side_effect=BlockingIOError), patch('rec_recovery_runtime_position.inspect') as probe:
            r=review(registry='r',lock='l',journal='j')
            probe.assert_not_called()
        self.assertEqual(r['action'],'MANUAL_REQUIRED')
        self.assertFalse(r['automatic_resume'])
