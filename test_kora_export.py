import unittest
from test_business_routes import BusinessServer
from kora_export import export_receivables

class KoraExportTests(unittest.TestCase):
    def test_stable_read_only_export(self):
        s=BusinessServer(self)
        a=s.chain("kora-test")
        s.ok("POST","/api/admin/billing/payments",dict(invoice_id=a["invoice"],reference="KORA-QA",amount="100",paid_date="2020-02-01"),status=201)
        before=s.fingerprint()
        with s.db() as db:
            report=export_receivables(db)
            self.assertEqual(report,export_receivables(db))
        self.assertEqual(report["items"][0]["balance"],"300")
        self.assertEqual(report["items"][0]["source_id"],a["invoice"])
        self.assertFalse(report["transfer_executed"])
        self.assertFalse(report["import_authorized"])
        self.assertEqual(s.fingerprint(),before)
