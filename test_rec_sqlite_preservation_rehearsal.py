import unittest
from rec_sqlite_preservation_rehearsal import exercise

class SqlitePreservationTests(unittest.TestCase):
    def test_current_writes_preserved(self):
        r=exercise()
        self.assertEqual(r['status'],'PASS')
        self.assertTrue(r['post_promotion_write_preserved'])
        self.assertFalse(r['real_data_verified'])
    def test_incompatible_schema_blocks(self):
        r=exercise(incompatible=True)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertFalse(r['data_restore_executed'])
