"""Mobile Money statements: imported by one person, recorded only by another, never above the balance."""
import threading
import unittest

import mobile_payments
from test_business_routes import BusinessServer

ROUTE = '/api/admin/billing/mobile-payments'
HEAD = 'reference;date;montant;devise;facture\n'


class MobilePaymentTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.o = self.s.chain('mm')  # receivable I-mm of 400 EUR
        self.importer = self.s.session('COMPTABLE', 'importer')
        self.approver = self.s.session('ADMIN', 'approver')

    def load(self, *lines, status=201, provider='ORANGE_MONEY', session=None, head=HEAD):
        return self.s.ok('POST', ROUTE, {'provider': provider, 'content': head + '\n'.join(lines)}, session or self.importer, status)

    def lines(self):
        return {x['reference']: x for x in self.s.ok('GET', ROUTE, session=self.importer)['items']}

    def decide(self, reference, status=201, decision='APPROUVE', session=None):
        return self.s.ok('POST', f"{ROUTE}/{self.lines()[reference]['id']}/decision", {'decision': decision, 'reason': 'Relevé vérifié'},
                         session or self.approver, status)

    def balance(self):
        return self.s.ok('GET', '/api/admin/billing')['items'][0]['balance']

    def test_import_records_nothing_until_someone_else_approves(self):
        result = self.load('OM-1;2020-02-10;150;EUR;I-mm')
        self.assertEqual((result['counts'], self.balance()), ({'A_VALIDER': 1}, '400'))
        line = self.lines()['OM-1']
        self.assertEqual((line['state'], line['partial'], line['invoice_reference']), ('A_VALIDER', True, 'I-mm'))
        self.decide('OM-1', 409, session=self.importer)
        self.assertEqual(self.s.call('POST', f"{ROUTE}/{line['id']}/decision", {'decision': 'APPROUVE', 'reason': 'R'}, admin=True)[0], 403)
        self.assertEqual(self.balance(), '400')
        self.decide('OM-1')
        self.assertEqual((self.balance(), self.lines()['OM-1']['state']), ('250', 'ENREGISTRE'))
        self.decide('OM-1', 409)
        with self.s.db() as db:
            self.assertEqual(db.execute('SELECT reference,amount,paid_date FROM payments').fetchall(), [('ORANGE_MONEY:OM-1', '150', '2020-02-10')])
            self.assertEqual(db.execute("SELECT count(*) FROM billing_events WHERE event='PAIEMENT_ENREGISTRE'").fetchone()[0], 1)

    def test_every_gap_is_named(self):
        self.load('A;2020-02-10;10;EUR;INCONNUE', 'B;2020-02-10;10;USD;I-mm', 'C;2020-02-10;400.01;EUR;I-mm', 'D;2020-02-10;300;EUR;I-mm',
                  'E;2020-02-10;200;EUR;I-mm', 'D;2020-02-10;300;EUR;I-mm')
        with self.s.db() as db:
            rows = db.execute('SELECT reference,state,detail FROM mobile_payment_lines ORDER BY line').fetchall()
        self.assertEqual(rows, [('A', 'ECART', 'FACTURE_INCONNUE'), ('B', 'ECART', 'DEVISE_DIFFERENTE'), ('C', 'ECART', 'SUPERIEUR_AU_SOLDE'),
                                ('D', 'A_VALIDER', ''), ('E', 'ECART', 'SUPERIEUR_AU_SOLDE'), ('D', 'DOUBLON', 'MEME_RELEVE')])
        self.decide('A', 409)

    def test_duplicates_between_imports_and_manual_entries(self):
        self.load('OM-1;2020-02-10;100;EUR;I-mm')
        self.assertTrue(self.load('OM-1;2020-02-10;100;EUR;I-mm', status=200)['existing'])
        self.assertEqual(self.load('om-1;2020-02-10;100;EUR;I-mm', 'OM-2;2020-02-11;50;EUR;I-mm')['counts'], {'DOUBLON': 1, 'A_VALIDER': 1})
        self.assertEqual(self.load('OM-1;2020-02-10;100;EUR;I-mm', provider='MTN_MOMO')['counts'], {'A_VALIDER': 1})
        self.s.ok('POST', '/api/admin/billing/payments', dict(invoice_id=self.o['invoice'], reference='OM-3', amount='10', paid_date='2020-02-12'), status=201)
        self.assertEqual(self.load('OM-3;2020-02-12;10;EUR;I-mm')['counts'], {'DOUBLON': 1})
        # Entered by hand between the import and the decision.
        self.s.ok('POST', '/api/admin/billing/payments', dict(invoice_id=self.o['invoice'], reference='OM-2', amount='50', paid_date='2020-02-11'), status=201)
        self.decide('OM-2', 409)
        self.assertEqual(self.balance(), '340')

    def test_refused_or_unmatched_line_can_be_imported_again(self):
        self.load('OM-1;2020-02-10;100;EUR;FAUTE', 'OM-2;2020-02-10;100;EUR;I-mm')
        self.decide('OM-2', decision='REJETE')
        self.assertEqual(self.balance(), '400')
        self.assertEqual(self.load('OM-1;2020-02-10;100;EUR;I-mm', 'OM-2;2020-02-10;100;EUR;I-mm', ' ')['counts'], {'A_VALIDER': 2})

    def test_balance_is_checked_again_at_approval(self):
        self.load('OM-1;2020-02-10;400;EUR;I-mm')
        self.s.ok('POST', '/api/admin/billing/credit-notes', dict(invoice_id=self.o['invoice'], reference='AV', amount='1', issued_date='2020-03-01', reason='R'), status=201)
        self.decide('OM-1', 409)
        self.assertEqual(self.balance(), '399')

    def test_phone_numbers_are_refused_or_dropped(self):
        for phone in ('622000000', '224622000000', '00224622000000'):
            self.assertIn('téléphone', self.load(f'{phone};2020-02-10;1;EUR;I-mm', status=400)['error'])
        self.load('OM-1;2020-02-10;1;EUR;I-mm;622000000', head='reference;date;montant;devise;facture;telephone\n', status=400)
        self.load('OM-1;2020-02-10;1;EUR;622000000')
        with self.s.db() as db:
            self.assertFalse([line for line in db.iterdump() if '622000000' in line])

    def test_invalid_files_store_nothing(self):
        for lines in (['OM;2999-01-01;1;EUR;I-mm'], ['OM;10/02/2020;1;EUR;I-mm'], ['OM;2020-02-10;0;EUR;I-mm'], ['OM;2020-02-10;1.5;GNF;I-mm'],
                      ['OM;2020-02-10;1;EUR'], ['=1+1;2020-02-10;1;EUR;I-mm'], [], ['OM;2020-02-10;1;EUR;I-mm', 'OM;2020-02-10;2;EUR;I-mm'],
                      [f'OM-{n};2020-02-10;1;EUR;I-mm' for n in range(mobile_payments.MAX_LINES + 1)]):
            self.assertIn('error', self.load(*lines, status=400))
        self.load('OM;2020-02-10;1;EUR;I-mm', provider='AUTRE', status=400)
        with self.s.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM mobile_payment_imports').fetchone()[0], 0)

    def test_error_names_the_line(self):
        self.assertIn('Ligne 3', self.load('OM-1;2020-02-10;1;EUR;I-mm', 'OM-2;2020-02-10;x;EUR;I-mm', status=400)['error'])

    def test_spreadsheet_variants(self):
        self.load('OM-1,2020-02-10,1,EUR,I-mm', head='﻿Reference,Date,Montant,Devise,Facture\r\n')

    def test_concurrent_approvals_record_once(self):
        self.load('OM-1;2020-02-10;100;EUR;I-mm')
        path, codes = f"{ROUTE}/{self.lines()['OM-1']['id']}/decision", []
        threads = [threading.Thread(target=lambda: codes.append(self.s.call('POST', path, {'decision': 'APPROUVE', 'reason': 'R'}, self.approver)[0]))
                   for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((sorted(codes), self.balance()), ([201, 409, 409, 409], '300'))


if __name__ == '__main__':
    unittest.main()
