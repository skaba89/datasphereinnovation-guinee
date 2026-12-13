"""Flows crossing the V326, V328, V331 and V332 lots: one corrected receipt is seen the same way everywhere."""
import unittest
from datetime import date
from decimal import Decimal

import kora_export
import notifications
from test_treasury_corrections import ROUTE, Finance

MOBILE = '/api/admin/billing/mobile-payments'


class IntegratedFinanceTests(Finance):
    def correct(self, reference, corrected):
        item = next(x for x in self.s.ok('GET', ROUTE, session=self.clerk)['items'] if x['reference'] == reference)
        rid = self.s.ok('POST', ROUTE, dict(source=item['source'], payment_id=item['payment_id'], current_amount=item['current_amount'],
                                            corrected_amount=corrected, reason='Erreur de saisie', evidence='Relevé'), self.clerk, 201)['id']
        self.s.ok('POST', ROUTE, dict(request_id=rid, decision='APPROUVE', reason='Vérifié'), self.boss, 201)

    def test_saas_reminder_follows_a_corrected_receipt(self):
        self.subscribe(['118'])  # 100 + 18 of tax: settled
        details = lambda: [x['details'] for x in notifications.saas_reminders(db, date.today()) if x['kind'] == 'SAAS_FACTURE']
        with self.s.db() as db:
            self.assertEqual(details(), [])
        self.correct('RS-0', '50')
        with self.s.db() as db:
            self.assertEqual(len(details()), 1)
            self.assertEqual(Decimal(details()[0].split()[0]), 68)

    def test_mobile_payment_correction_reaches_the_kora_export(self):
        self.s.ok('POST', MOBILE, {'provider': 'ORANGE_MONEY', 'content': 'reference;date;montant;devise;facture\nOM-9;2020-02-10;400;EUR;I-tc'}, self.clerk, 201)
        line = self.s.ok('GET', MOBILE, session=self.boss)['items'][0]
        self.s.ok('POST', f"{MOBILE}/{line['id']}/decision", {'decision': 'APPROUVE', 'reason': 'Relevé vérifié'}, self.boss, 201)
        self.correct('ORANGE_MONEY:OM-9', '0')
        with self.s.db() as db:
            row = kora_export.export_receivables(db)['items'][0]
        self.assertEqual([Decimal(row[k]) for k in ('amount', 'paid', 'balance')], [400, 0, 400])


if __name__ == '__main__':
    unittest.main()
