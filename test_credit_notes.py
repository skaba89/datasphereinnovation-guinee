"""Credit notes: one balance rule across finance, portal, dashboards, reminders and the Kora handoff."""
import threading
import unittest
from datetime import date
from decimal import Decimal

import alerts
import controlling
import credit_notes
import kora_export
import reporting
import sqlite3
import weekly_report
from test_business_routes import BusinessServer

ROUTE = '/api/admin/billing/credit-notes'


class CreditNoteTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.o = self.s.chain('cn')  # receivable of 400 EUR out of 500 EUR of validated work, due 2020-02-01
        self.client = self.s.session('CLIENT', 'client', organization=self.o['organization'])

    def credit(self, amount, status=201, reference='AV-1', **extra):
        return self.s.ok('POST', ROUTE, dict(invoice_id=self.o['invoice'], reference=reference, amount=amount,
                                             issued_date='2020-03-01', reason='Remise motif interne') | extra, status=status)

    def pay(self, amount, status=201, reference='P-1'):
        return self.s.ok('POST', '/api/admin/billing/payments',
                         dict(invoice_id=self.o['invoice'], reference=reference, amount=amount, paid_date='2020-02-15'), status=status)

    def ledger(self):
        data = self.s.ok('GET', '/api/admin/billing')
        return data['items'][0], data['totals']['EUR']

    def test_credit_reduces_the_balance_everywhere(self):
        self.pay('100')
        self.credit('50')
        item, totals = self.ledger()
        self.assertEqual((item['amount'], item['credited'], item['paid'], item['balance']), ('400', '50', '100', '250'))
        self.assertEqual((totals['invoiced'], totals['credited'], totals['paid'], totals['balance'], totals['overdue']),
                         ('400', '50', '100', '250', '250'))
        self.assertEqual(self.s.ok('GET', '/api/admin/billing/receivables')['items'][0]['balance'], '250')
        contract = self.s.ok('GET', '/api/admin/billing/contracts')['items'][0]
        self.assertEqual([Decimal(contract[k]) for k in ('invoiced', 'paid', 'balance', 'overdue', 'remaining_billable')], [350, 100, 250, 250, 150])
        self.assertEqual(Decimal(self.s.ok('GET', '/api/admin/billing/forecast')['items'][0]['overdue']), 250)
        overview = self.s.ok('GET', f"/api/admin/crm/organizations/{self.o['organization']}/overview")
        self.assertEqual(overview['billing_totals']['EUR'], {'invoiced': '350', 'balance': '250'})
        self.assertIn('AVOIR', [event['kind'] for event in overview['timeline']])
        with self.s.db() as db:
            self.assertEqual([x['details'] for x in alerts.snapshot(db, date.today()) if x['kind'] == 'FACTURE'], ['250 EUR restant'])
            mission = controlling.snapshot(db, date.today().isoformat())['missions'][0]
        self.assertEqual([Decimal(mission[k]) for k in ('invoiced', 'received', 'receivable', 'overdue')], [350, 100, 250, 250])

    def test_client_sees_the_credit_without_the_internal_reason(self):
        self.credit('50')
        code, body = self.s.call('GET', '/api/admin/client-portal?kind=invoices', session=self.client)
        self.assertEqual(code, 200)
        self.assertNotIn(b'motif interne', body)
        data = self.s.ok('GET', '/api/admin/client-portal?kind=invoices', session=self.client)
        self.assertEqual(data['items'][0]['credits'], [{'reference': 'AV-1', 'amount': '50', 'issued_on': '2020-03-01'}])
        self.assertEqual(data['invoice_totals']['EUR'], {'amount': '400', 'credited': '50', 'paid': '0', 'balance': '350'})

    def test_bounds(self):
        self.pay('100')
        self.credit('300.01', 409)
        for bad in ('0', '-1', '1.001', 'NaN', 'x', ''):
            self.credit(bad, 400)
        self.credit('10', 400, issued_date='2999-01-01')
        self.credit('10', 400, reason=' ')
        self.credit('10', 400, invoice_id='absent')
        self.credit('10', 400, extra='x')
        self.credit('300')
        self.assertEqual(self.ledger()[0]['balance'], '0')
        self.credit('1', 409, 'AV-2')
        self.pay('1', 409, 'P-2')
        self.s.ok('POST', '/api/admin/billing/reminders', dict(invoice_id=self.o['invoice'], channel='EMAIL', note='N'), status=409)
        self.assertEqual(self.s.ok('GET', '/api/admin/billing/receivables')['total'], 0)

    def test_reference_is_unique_case_insensitive(self):
        self.credit('1')
        self.credit('1', 409, 'av-1')
        self.assertEqual(self.ledger()[0]['credited'], '1')

    def test_credited_work_can_be_invoiced_again(self):
        invoice = dict(mission_id=self.o['mission'], reference='I-2', amount='150', due_date='2020-04-01')
        self.s.ok('POST', '/api/admin/billing/invoices', invoice, status=409)
        self.credit('50')
        self.s.ok('POST', '/api/admin/billing/invoices', invoice, status=201)

    def test_concurrent_credits_never_exceed_the_balance(self):
        codes = []

        def send(n):
            codes.append(self.s.call('POST', ROUTE, dict(invoice_id=self.o['invoice'], reference=f'C-{n}', amount='300',
                                     issued_date='2020-03-01', reason='R'), admin=True)[0])
        threads = [threading.Thread(target=send, args=(n,)) for n in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(codes), [201, 409, 409, 409])
        self.assertEqual(self.ledger()[0]['balance'], '100')

    def test_reports_and_kora_handoff(self):
        self.credit('50')
        with self.s.db() as db:
            db.row_factory = sqlite3.Row
            march = reporting.report(db, '2020-03-01', '2020-03-31')
            self.assertEqual([(r['period'], Decimal(r['invoiced'])) for r in march], [('2020-03', -50)])
        with self.s.db() as db:
            self.assertEqual(weekly_report.compute(db, date(2020, 3, 9))['overdue_receivables'], {'EUR': '350'})
            export = kora_export.export_receivables(db)
            self.assertEqual({k: export['items'][0][k] for k in ('amount', 'paid', 'credited', 'balance')},
                             {'amount': '400', 'paid': '0', 'credited': '50', 'balance': '350'})
            self.assertEqual(export['schema_version'], 2)
            export['items'][0]['credited'] = '0'
            with self.assertRaises(ValueError):
                kora_export.verify_export(export)

    def test_existing_database_gets_the_table(self):
        with self.s.db() as db, db:
            db.execute('DROP TABLE credit_notes')
        with self.s.db() as db:
            self.assertEqual(credit_notes.credited(db, self.o['invoice']), 0)


if __name__ == '__main__':
    unittest.main()
