"""Financial rejection must preserve business records, over real HTTP and SQLite."""
import unittest
from test_business_routes import BusinessServer

class PaymentRejectionEvidenceTests(unittest.TestCase):
    def test_overpayment_and_duplicate_preserve_records(self):
        s = BusinessServer(self)
        chain = s.chain("payment-evidence")
        path = "/api/admin/billing/payments"
        payload = dict(invoice_id=chain["invoice"], reference="PAY-EVIDENCE",
                       amount="401", paid_date="2020-02-01")
        before = s.fingerprint()
        self.assertEqual(s.call("POST", path, payload, admin=True)[0], 409)
        self.assertEqual(s.fingerprint(), before)
        payload["amount"] = "100"
        s.ok("POST", path, payload, status=201)
        after = s.fingerprint()
        self.assertEqual(s.call("POST", path, payload, admin=True)[0], 409)
        self.assertEqual(s.fingerprint(), after)
        with s.db() as db:
            self.assertEqual(db.execute("SELECT amount FROM payments").fetchall(), [("100",)])
