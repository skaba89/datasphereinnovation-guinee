import unittest
from rec_restore_qualification import qualify, valid_objective

class RestoreObjectiveBoundsTests(unittest.TestCase):
    def test_invalid_objectives_rejected_before_io(self):
        for value in (True, False, -1, float("nan"), float("inf"), "7200"):
            with self.subTest(value=value):
                self.assertFalse(valid_objective(value))
                report = qualify(None, None, None, receipt={}, keys={}, releases=[],
                                 temporary_root=None, max_rto=value)
                self.assertEqual(report["status"], "BLOCKED")
                self.assertEqual(report["failure"], "invalid_objectives")
                self.assertFalse(report["production_authorized"])

    def test_optional_nonnegative_finite_objectives(self):
        for value in (None, 0, 1, 0.1, 7200):
            self.assertTrue(valid_objective(value))
