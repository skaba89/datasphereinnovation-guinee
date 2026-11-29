import unittest
from rec_transaction_pointer_cycle import exercise

class TransactionPointerCycleTests(unittest.TestCase):
    def test_complete(self):
        r=exercise()
        self.assertEqual((r['status'],r['journal_state'],r['pointer_position']),('PASS','COMMITTED','TARGET'))
        self.assertFalse(r['installed_registry_modified'])
    def test_interrupted_before_replace(self):
        r=exercise(interrupt_at='before_replace')
        self.assertEqual((r['status'],r['journal_state'],r['pointer_position']),('BLOCKED','VERIFYING','SOURCE'))
        self.assertTrue(r['manual_review_required'])
    def test_interrupted_after_replace(self):
        r=exercise(interrupt_at='after_replace')
        self.assertEqual((r['status'],r['journal_state'],r['pointer_position']),('BLOCKED','VERIFYING','TARGET'))
        self.assertFalse(r['automatic_resume'])
