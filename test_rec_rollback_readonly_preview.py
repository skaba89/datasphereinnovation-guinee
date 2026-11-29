import unittest
from unittest.mock import patch
from rec_rollback_readonly_preview import preview

class RollbackPreviewTests(unittest.TestCase):
    def test_lock_contention_blocks(self):
        with patch('rec_rollback_readonly_preview.exclusive_lock',side_effect=BlockingIOError):
            r=preview(registry='r',lock='l',journal='j',observation={},compatibility={},recovery_observation={})
        self.assertEqual(r['status'],'BLOCKED')
        self.assertFalse(r['journal_modified'])
        self.assertFalse(r['data_restore_executed'])
    def test_invalid_state_no_mutation(self):
        with patch('rec_rollback_readonly_preview.exclusive_lock'), patch('rec_rollback_readonly_preview.Registry'), patch('rec_rollback_readonly_preview.Journal') as j, patch('rec_rollback_readonly_preview.validate',return_value='PREPARED'):
            r=preview(registry='r',lock='l',journal='j',observation={},compatibility={},recovery_observation={})
            j.return_value.__enter__.return_value.advance.assert_not_called()
        self.assertEqual(r['status'],'BLOCKED')
