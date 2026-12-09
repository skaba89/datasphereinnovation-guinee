import copy
import unittest
from mobile_payment_reconciliation import reconcile_batch

class PaymentBatchTests(unittest.TestCase):
    def test_duplicates_and_cumulative_balance(self):
        a=dict(provider="ORANGE_MONEY",reference="TX1",currency="GNF",amount="7000",invoice_reference="INV")
        invoices=[dict(currency="GNF",reference="INV",balance="10000")]
        candidates=[a,a.copy(),a|dict(reference="TX2",amount="4000"),a|dict(reference="TX3",amount="3000")]
        before=copy.deepcopy(invoices)
        result=reconcile_batch(candidates,invoices)
        self.assertEqual([x["status"] for x in result["items"]],["REVIEW_REQUIRED","DUPLICATE","UNMATCHED","REVIEW_REQUIRED"])
        self.assertEqual(invoices,before)
        self.assertFalse(result["payment_recorded"])
        self.assertFalse(result["provider_verified"])
        with self.assertRaises(ValueError):reconcile_batch([a],invoices+invoices)
        with self.assertRaises(ValueError):reconcile_batch([a|dict(amount="NaN")],[])
