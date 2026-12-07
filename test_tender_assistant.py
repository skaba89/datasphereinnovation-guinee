import unittest
from datetime import date
from tender_assistant import prepare_brief

class TenderAssistantTests(unittest.TestCase):
    def test_deadlines_and_missing_fields(self):
        base=dict(title="QA",client="Fictif",deadline="2026-12-10",reference="",owner="",budget="",currency="GNF",stage="VEILLE")
        report=prepare_brief(base,today=date(2026,12,7))
        self.assertEqual(report["days_remaining"],3)
        self.assertEqual(report["attention"],"URGENT")
        self.assertEqual(report["missing_fields"],["reference","owner","budget"])
        self.assertFalse(report["ai_generated"])
        self.assertFalse(report["submission_authorized"])
        self.assertFalse(report["external_transfer"])
        self.assertEqual(prepare_brief(base,today=date(2026,12,11))["attention"],"EXPIRED")
        self.assertEqual(prepare_brief(base,today=date(2026,11,1))["attention"],"REVIEW")
        with self.assertRaises(ValueError):
            prepare_brief(dict(base,deadline="invalid"),today=date(2026,12,7))
