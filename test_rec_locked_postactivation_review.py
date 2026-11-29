import unittest
from unittest.mock import patch
from rec_locked_postactivation_review import collect

class LockedPostactivationTests(unittest.TestCase):
    def test_lock_contention(self):
        with patch('rec_locked_postactivation_review.exclusive_lock',side_effect=BlockingIOError):
            r=collect(registry='r',lock='l',journal='j',expected_head='h',expected_baseline_sha256='b')
        self.assertEqual(r['status'],'BLOCKED')
        self.assertFalse(r['operational_permit'])
    def test_wrong_state_no_docker(self):
        with patch('rec_locked_postactivation_review.exclusive_lock'), patch('rec_locked_postactivation_review.Registry'), patch('rec_locked_postactivation_review.Journal'), patch('rec_locked_postactivation_review.validate',return_value='AUTHORIZED'), patch('rec_locked_postactivation_review.inspect') as probe:
            r=collect(registry='r',lock='l',journal='j',expected_head='h',expected_baseline_sha256='b')
            probe.assert_not_called()
        self.assertEqual(r['status'],'BLOCKED')
