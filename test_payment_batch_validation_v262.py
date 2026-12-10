import unittest
from mobile_payment_reconciliation import reconcile_batch

class PaymentValidationTests(unittest.TestCase):
    def test_conflicting_duplicates_and_fractional_balance(self):
        a=dict(provider="ORANGE_MONEY",reference="TX1",currency="GNF",amount="100",invoice_reference="INV")
        invoice=dict(currency="GNF",reference="INV",balance="1000")
        for candidates,rows in (([a,a|{"amount":"200"}],[invoice]),([a],[invoice|{"balance":"1000.5"}]),([a|{"invoice_reference":""}],[invoice])):
            with self.assertRaises(ValueError): reconcile_batch(candidates,rows)
        self.assertEqual(reconcile_batch([a,a.copy()],[invoice])["items"][1]["status"],"DUPLICATE")
