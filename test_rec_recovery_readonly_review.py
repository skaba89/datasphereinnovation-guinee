import unittest
from unittest.mock import patch
from rec_recovery_readonly_review import review

class RecoveryReadonlyTests(unittest.TestCase):
    def test_lock_contention_never_resumes(self):
        with patch('rec_recovery_readonly_review.exclusive_lock',side_effect=BlockingIOError):
            r=review(registry='r',lock='l',journal='j')
        self.assertEqual(r['action'],'MANUAL_REQUIRED')
        self.assertFalse(r['automatic_resume'])
        self.assertFalse(r['rollback_executed'])
