import unittest
from test_business_routes import BusinessServer

class ClientInvoiceTotalsTests(unittest.TestCase):
    def test_totals_are_scoped_and_filtered(self):
        s=BusinessServer(self)
        a=s.chain("client-total-a")
        s.chain("client-total-b")
        token=s.session("CLIENT",organization=a["organization"])
        route="/api/admin/client-portal?kind=invoices"
        result=s.ok("GET",route,session=token)
        self.assertEqual(result["total"],1)
        self.assertEqual(result["invoice_totals"],{"EUR":{"amount":"400","credited":"0","paid":"0","balance":"400"}})
        self.assertEqual(s.ok("GET",route+"&q=nonexistent",session=token)["invoice_totals"],{})
        s.ok("POST","/api/admin/billing/payments",dict(invoice_id=a["invoice"],reference="QA-TOTAL",amount="100",paid_date="2020-02-01"),status=201)
        self.assertEqual(s.ok("GET",route,session=token)["invoice_totals"],{"EUR":{"amount":"400","credited":"0","paid":"100","balance":"300"}})
