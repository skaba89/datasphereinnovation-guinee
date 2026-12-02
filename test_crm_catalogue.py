"""Internal product catalogue: honest statuses, stable identifiers, usable by SaaS simulation."""
import re
import unittest

import crm


class InternalCatalogueTests(unittest.TestCase):
    def test_entries_are_complete_and_unique(self):
        ids = [p['id'] for p in crm.CATALOGUE]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len({p['name'] for p in crm.CATALOGUE}), len(ids))
        for product in crm.CATALOGUE:
            with self.subTest(product=product['id']):
                self.assertEqual(set(product), {'id', 'name', 'sector', 'status', 'scope', 'conditions'})
                self.assertRegex(product['id'], r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
                for key in ('name', 'sector', 'scope', 'conditions'):
                    self.assertGreaterEqual(len(product[key].strip()), 3)

    def test_no_entry_claims_commercial_availability(self):
        for product in crm.CATALOGUE:
            with self.subTest(product=product['id']):
                self.assertIn(product['status'], crm.CATALOGUE_STATUSES)
                text = ' '.join(product.values())
                self.assertIsNone(re.search(r'\b(disponible|commercialisé|en production|certifié)\b', text, re.I))

    def test_expected_products_present(self):
        self.assertTrue({'minefleet360', 'kora-finance', 'gestion-scolaire-pro', 'makitiplus', 'guinee-logistique',
                         'rights360-africa', 'coderoute-guinee'} <= {p['id'] for p in crm.CATALOGUE})

    def test_new_products_usable_in_simulation_only(self):
        for product_id in ('rights360-africa', 'coderoute-guinee'):
            result = crm.simulate_saas({'product_id': product_id, 'currency': 'GNF', 'cycle': 'MONTHLY',
                                        'quantity': 2, 'unit_price': '1000', 'options': '0', 'setup': '0',
                                        'training': '0'})
            self.assertEqual((result['arr'], result['simulation_only']), ('24000', True))


if __name__ == '__main__':
    unittest.main()
