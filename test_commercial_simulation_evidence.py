"""Commercial estimates are currency-aware and never create subscriptions."""
import unittest
import crm

class CommercialSimulationEvidenceTests(unittest.TestCase):
    def test_monthly_and_annual_estimates(self):
        base = dict(product_id="kora-finance", currency="EUR", cycle="MONTHLY",
                    quantity=2, unit_price="10.50", options="2.00", setup="30.00",
                    training="5.00")
        monthly = crm.simulate_saas(base)
        self.assertEqual((monthly["mrr"], monthly["arr"], monthly["first_year"]),
                         ("23.00", "276.00", "311.00"))
        annual = crm.simulate_saas(dict(base, cycle="ANNUAL", unit_price="126.00", options="24.00"))
        self.assertEqual((annual["mrr"], annual["arr"], annual["first_year"]),
                         ("23.00", "276.00", "311.00"))
        self.assertTrue(monthly["simulation_only"])
        self.assertTrue(annual["simulation_only"])

    def test_invalid_quantity_and_currency_precision(self):
        base = dict(product_id="kora-finance", currency="GNF", cycle="MONTHLY",
                    quantity=1, unit_price="1000", options="0", setup="0", training="0")
        for changes in ({"quantity": True}, {"quantity": 0}, {"unit_price": "1000.01"},
                        {"currency": "XXX"}, {"product_id": "unknown"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    crm.simulate_saas(dict(base, **changes))
