import unittest
from test_business_routes import BusinessServer

class ClientPaymentE2E(unittest.TestCase):
    def test_invoice_payment_and_isolation(self):
        s=BusinessServer(self)
        a=s.chain("e2e-fin-a")
        b=s.chain("e2e-fin-b")
        first=s.session("CLIENT","fin-client-a",organization=a["organization"])
        second=s.session("CLIENT","fin-client-b",organization=b["organization"])
        path="/api/admin/client-portal?kind=invoices"
        self.assertEqual(s.ok("GET",path,session=first)["items"][0]["reference"],"I-e2e-fin-a")
        s.ok("POST","/api/admin/billing/payments",dict(invoice_id=a["invoice"],reference="QA-E2E",amount="100",paid_date="2020-02-01"),status=201)
        before=s.fingerprint()
        for token,balance,reference in ((first,"300","I-e2e-fin-a"),(second,"400","I-e2e-fin-b")):
            result=s.ok("GET",path,session=token)
            self.assertEqual(result["total"],1)
            self.assertEqual(result["items"][0]["reference"],reference)
            self.assertEqual(result["invoice_totals"]["EUR"]["balance"],balance)
        self.assertEqual(s.fingerprint(),before)
