import unittest
from mobile_payment_reconciliation import match_candidate

class MobilePaymentReconciliationTests(unittest.TestCase):
    def test_matching_does_not_record_payment(self):
        candidate=dict(provider="ORANGE_MONEY",reference="QA-001",currency="GNF",amount="10000",invoice_reference="INV-1")
        invoice=dict(currency="GNF",reference="INV-1",balance="12000")
        result=match_candidate(candidate,invoice)
        self.assertEqual(result["status"],"REVIEW_REQUIRED")
        self.assertFalse(result["provider_verified"])
        self.assertFalse(result["payment_recorded"])
        for change in (dict(amount="13000"),dict(currency="XOF"),dict(invoice_reference="INV-2")):
            self.assertEqual(match_candidate(candidate|change,invoice)["status"],"UNMATCHED")
        for amount in ("0","-1","1.5","NaN"):
            with self.assertRaises(ValueError):
                match_candidate(candidate|dict(amount=amount),invoice)
