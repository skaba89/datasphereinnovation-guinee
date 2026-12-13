"""V327-V329: SaaS receipts in the treasury, corrected receipts (four eyes), suspended subscriptions."""
import json
import threading
import unittest
from datetime import date, timedelta
from decimal import Decimal

import alerts
import controlling
import crm
import kora_export
import reporting
import treasury
from test_business_routes import ZERO, BusinessServer
from test_saas_changes import INPUTS, shift

ROUTE = '/api/admin/billing/payment-corrections'
TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()


class Finance(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.o = self.s.chain('tc')  # receivable of 400 EUR
        self.clerk = self.s.session('COMPTABLE', 'clerk')
        self.boss = self.s.session('ADMIN', 'boss')

    def pay(self, amount, reference='P-1', status=201, paid_date='2020-02-15'):
        return self.s.ok('POST', '/api/admin/billing/payments',
                         dict(invoice_id=self.o['invoice'], reference=reference, amount=amount, paid_date=paid_date), status=status)

    def subscribe(self, receipts=()):
        """Monthly 100 EUR subscription started two months ago, first period invoiced, optional receipts."""
        s = self.s
        oid = s.ok('POST', '/api/admin/crm/saas-offers', dict(
            opportunity_id=self.o['opportunity'], title='Offre', valid_until='2099-12-31', inputs=INPUTS), status=201)['id']
        for version, action in enumerate(('VALIDEE', 'TRANSMISE', 'ACCEPTEE'), 1):
            s.ok('POST', f'/api/admin/crm/saas-offers/{oid}/decision', dict(version=version, action=action, evidence='E'))
        self.sub = s.ok('POST', '/api/admin/crm/saas-subscriptions', dict(
            offer_id=oid, starts_on='2098-01-01', ends_on='2099-01-01', reference='Contrat'), status=201)['id']
        with s.db() as db, db:
            db.execute('UPDATE saas_subscriptions SET starts_on=?,ends_on=? WHERE id=?', (shift(-2), shift(10), self.sub))
        self.billing = f'/api/admin/crm/saas-subscriptions/{self.sub}/billing'
        s.ok('POST', self.billing, dict(period_start=shift(-2)), status=201)
        s.ok('POST', self.billing, dict(action='invoice', period_start=shift(-2), reference='FS-1', issued_on=shift(-2),
                                        due_on=shift(-1), tax='18'), status=201)
        for i, amount in enumerate(receipts):
            s.ok('POST', self.billing, dict(action='receipt', period_start=shift(-2), reference=f'RS-{i}', paid_on=YESTERDAY,
                                            amount=amount), status=201)


class TreasuryTests(Finance):
    def partner(self):
        """Two commissions paid: 5 EUR also recorded as an expense, 7 EUR only in the partner register."""
        with self.s.db() as db, db:
            db.execute("INSERT INTO organizations(id,name,name_key,kind,country,notes) VALUES('pa','Partenaire','partenaire','PARTENAIRE','','')")
            db.execute("INSERT INTO partner_agreements VALUES('ag','pa','A','APPORT','2020-01-01','2099-01-01','10','t')")
            db.execute("INSERT INTO partner_referrals VALUES(?,'ag','EUR','400','12','t','2020-01-01')", (self.o['opportunity'],))
            db.execute("INSERT INTO partner_commission_approvals VALUES(?,'12','AP','2020-01-01','t')", (self.o['opportunity'],))
            for ident, reference, amount in (('c1', 'COM-1', '5'), ('c2', 'COM-2', '7')):
                db.execute('INSERT INTO partner_commission_payments VALUES(?,?,?,?,?,?)', (ident, self.o['opportunity'], reference, amount, YESTERDAY, 't'))
        for reference, amount in (('COM-1', '5'), ('DEP', '30')):
            self.s.ok('POST', '/api/admin/billing/expenses', dict(reference=reference, currency='EUR', amount=amount, paid_date=YESTERDAY,
                      category='AUTRE', description='D', mission_id=''), status=201)

    def test_one_treasury_for_missions_and_saas(self):
        self.pay('100', paid_date=YESTERDAY)
        self.subscribe(['50', '68'])
        self.partner()
        cash = {r['currency']: r for r in self.s.ok('GET', '/api/admin/billing/expenses')['cash']}['EUR']
        self.assertEqual([Decimal(cash[k]) for k in ('mission_received', 'saas_received', 'received', 'outflows', 'net_flow', 'commissions_outside')],
                         [100, 118, 218, 35, 183, 7])
        with self.s.db() as db:
            import sqlite3
            db.row_factory = sqlite3.Row
            monthly = [r for r in reporting.report(db, YESTERDAY, TODAY) if r['currency'] == 'EUR']
            _, annual = reporting.consolidated(db, YESTERDAY[:4], TODAY)
            self.assertEqual(controlling.snapshot(db, TODAY)['cash'], treasury.cash(db))
        total = lambda key: sum(Decimal(r[key]) for r in monthly)
        self.assertEqual([total(k) for k in ('received', 'saas_received', 'outflows', 'net_flow')], [218, 118, 35, 183])
        year = next(r for r in annual if r['currency'] == 'EUR')
        self.assertEqual((Decimal(year['received']), Decimal(year['saas_received'])), (218, 118))
        # The consolidation also holds the commissions that no expense records; nothing is counted twice.
        self.assertEqual(Decimal(year['outflows']), Decimal(cash['outflows']) + Decimal(cash['commissions_outside']))
        self.assertEqual(Decimal(year['net_flow']), Decimal(cash['net_flow']) - Decimal(cash['commissions_outside']))

    def test_unresolved_commission_conflict_is_not_hidden(self):
        self.partner()
        with self.s.db() as db, db:
            db.execute("UPDATE expenses SET amount='6' WHERE reference='COM-1'")
            self.assertIsNone(treasury.cash(db)[0]['commissions_outside'])


class CorrectionTests(Finance):
    def entry(self, reference, session=None):
        items = self.s.ok('GET', ROUTE + '?q=' + reference, session=session or self.clerk)['items']
        self.assertEqual(len(items), 1)
        return items[0]

    def propose(self, reference, corrected, status=201, session=None, **changes):
        x = self.entry(reference)
        return self.s.ok('POST', ROUTE, dict(source=x['source'], payment_id=x['payment_id'], current_amount=x['current_amount'],
                         corrected_amount=corrected, reason='Erreur de saisie', evidence='Relevé 12') | changes, session=session or self.clerk, status=status)

    def decide(self, rid, decision='APPROUVE', status=201, session=None):
        return self.s.ok('POST', ROUTE, dict(request_id=rid, decision=decision, reason='Contrôlé'), session=session or self.boss, status=status)

    def rows(self, sql):
        with self.s.db() as db:
            return [tuple(r) for r in db.execute(sql)]

    def test_mission_correction_reaches_every_balance(self):
        client = self.s.session('CLIENT', 'client', organization=self.o['organization'])
        self.pay('400')
        rid = self.propose('P-1', '40')['id']
        self.assertEqual(self.s.ok('GET', '/api/admin/billing')['items'][0]['balance'], '0')  # a request changes nothing
        self.decide(rid)
        self.assertEqual(self.rows('SELECT reference,amount,paid_date FROM payments'), [('P-1', '400', '2020-02-15')])
        item = self.s.ok('GET', '/api/admin/billing')['items'][0]
        self.assertEqual([Decimal(item[k]) for k in ('paid', 'balance')], [40, 360])
        self.assertEqual(Decimal(self.s.ok('GET', '/api/admin/billing/receivables')['items'][0]['balance']), 360)
        contract = self.s.ok('GET', '/api/admin/billing/contracts')['items'][0]
        self.assertEqual([Decimal(contract[k]) for k in ('paid', 'balance', 'overdue')], [40, 360, 360])
        self.assertEqual(Decimal(self.s.ok('GET', '/api/admin/billing/forecast')['items'][0]['overdue']), 360)
        overview = self.s.ok('GET', f"/api/admin/crm/organizations/{self.o['organization']}/overview")
        self.assertEqual(Decimal(overview['billing_totals']['EUR']['balance']), 360)
        code, body = self.s.call('GET', '/api/admin/client-portal?kind=invoices', session=client)
        self.assertNotIn('Erreur de saisie', body.decode())
        portal = json.loads(body)['items'][0]
        self.assertEqual((code, Decimal(portal['paid']), Decimal(portal['balance'])), (200, 40, 360))
        self.assertEqual([(p['reference'], Decimal(p['amount'])) for p in portal['payments']], [('P-1', 400), ('Correction P-1', -360)])
        with self.s.db() as db:
            self.assertEqual([Decimal(x['details'].split()[0]) for x in alerts.snapshot(db, date.today()) if x['kind'] == 'FACTURE'], [360])
            mission = controlling.snapshot(db, TODAY)['missions'][0]
            self.assertEqual([Decimal(mission[k]) for k in ('received', 'receivable')], [40, 360])
            row = kora_export.export_receivables(db)['items'][0]
            self.assertEqual([Decimal(row[k]) for k in ('paid', 'balance')], [40, 360])
            # Booked on the day of approval: the past month is not rewritten.
            self.assertEqual(Decimal(reporting.report(db, '2020-02-01', '2020-02-29')[0]['received']), 400)
            self.assertEqual(Decimal(reporting.report(db, TODAY, TODAY)[0]['received']), -360)
            self.assertEqual(Decimal(treasury.cash(db)[0]['received']), 40)
        self.pay('361', 'P-2', 409)
        self.pay('360', 'P-2')

    def test_saas_correction_reaches_every_balance(self):
        self.subscribe(['118'])
        self.decide(self.propose('RS-0', '18')['id'])
        item = self.s.ok('GET', '/api/admin/billing/saas-receivables')['items'][0]
        self.assertEqual((Decimal(item['paid']), Decimal(item['balance']), item['status']), (18, 100, 'EN_RETARD'))
        group = self.s.ok('GET', '/api/admin/billing/saas-profitability')['groups'][0]
        self.assertEqual(Decimal(group['received_ttc']), 18)
        monthly = self.s.ok('GET', '/api/admin/billing/saas-monthly')['items']
        self.assertEqual(sum(Decimal(x['received_ttc']) for x in monthly if x['month'] >= TODAY[:4]), 18 if YESTERDAY[:4] == TODAY[:4] else -100)
        metrics = self.s.ok('GET', '/api/admin/crm/saas-subscriptions')['metrics']['billing_groups'][0]
        self.assertEqual([Decimal(metrics[k]) for k in ('received', 'outstanding')], [18, 100])
        with self.s.db() as db:
            self.assertEqual(Decimal(treasury.cash(db)[0]['saas_received']), 18)

    def test_four_eyes(self):
        self.pay('100')
        x = self.entry('P-1')
        self.assertTrue(x['can_propose'])
        payload = dict(source=x['source'], payment_id=x['payment_id'], current_amount='100', corrected_amount='10', reason='R', evidence='E')
        self.s.ok('POST', ROUTE, payload, status=403)  # shared administration token: no named author
        rid = self.propose('P-1', '10', session=self.boss)['id']
        self.assertFalse(self.entry('P-1', self.boss)['history'][0]['can_decide'])
        self.decide(rid, status=409)  # own request
        self.decide(rid, status=403, session=self.clerk)
        other = self.s.session('ADMIN', 'other')
        self.assertTrue(self.entry('P-1', other)['history'][0]['can_decide'])
        self.decide(rid, session=other)
        self.assertEqual(self.entry('P-1')['history'][0]['reviewer'], 'other')

    def test_no_double_correction(self):
        self.pay('100')
        rid = self.propose('P-1', '10')['id']
        self.propose('P-1', '10', 409)
        self.propose('P-1', '20', 409)
        codes = []
        threads = [threading.Thread(target=lambda: codes.append(self.s.call(
            'POST', ROUTE, dict(request_id=rid, decision='APPROUVE', reason='R'), self.boss)[0])) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(codes), [201, 409, 409, 409])
        self.assertEqual([Decimal(r[0]) for r in self.rows('SELECT amount FROM payment_movements ORDER BY paid_date')], [100, -90])
        self.propose('P-1', '20', 409, current_amount='100')  # stale page
        self.propose('P-1', '10', 409)  # nothing to correct
        self.decide(self.propose('P-1', '0')['id'])  # the correction itself may be corrected
        self.assertEqual(Decimal(self.entry('P-1')['current_amount']), 0)
        self.assertEqual(Decimal(self.s.ok('GET', '/api/admin/billing')['items'][0]['balance']), 400)

    def test_rejection_and_balance(self):
        self.pay('100')
        self.pay('200', 'P-2')
        self.decide(self.propose('P-1', '10')['id'], 'REJETE')
        self.assertEqual(Decimal(self.entry('P-1')['current_amount']), 100)
        self.propose('P-1', '200.01', 409)
        rid = self.propose('P-1', '200')['id']
        self.pay('50', 'P-3')  # the open balance shrinks before the decision
        self.decide(rid, status=409)
        self.decide(rid, 'REJETE')
        self.assertEqual(self.s.ok('GET', '/api/admin/billing')['items'][0]['balance'], '50')

    def test_refused_input(self):
        self.pay('100')
        for changes in (dict(corrected_amount='-1'), dict(corrected_amount='1.001'), dict(corrected_amount='NaN'), dict(reason=' '),
                        dict(evidence=''), dict(source='AUTRE'), dict(extra='x'), dict(payment_id=7)):
            with self.subTest(changes=changes):
                self.propose('P-1', changes.pop('corrected_amount', '10'), 400, **changes)
        self.propose('P-1', '10', 409, payment_id=ZERO)
        self.decide(ZERO, status=409)
        self.assertEqual(self.rows('SELECT count(*) FROM payment_correction_requests'), [(0,)])
        self.s.ok('GET', ROUTE + '?state=x', status=400)

    def test_pending_filter(self):
        self.pay('100')
        self.pay('50', 'P-2')
        self.propose('P-2', '5')
        data = self.s.ok('GET', ROUTE + '?state=PENDING')
        self.assertEqual(([x['reference'] for x in data['items']], data['total'], data['pending']), (['P-2'], 1, 1))


class SuspensionTests(Finance):
    def decide(self, action, version):
        self.s.ok('POST', f'/api/admin/crm/saas-subscriptions/{self.sub}/decision',
                  dict(version=version, action=action, effective_on=TODAY, evidence='E'))

    def metrics(self):
        return self.s.ok('GET', '/api/admin/crm/saas-subscriptions')['metrics']

    def report(self, day=TODAY):
        with self.s.db() as db:
            return crm.saas_commercial_report(db, day)['items'][0]

    def test_suspended_subscription_leaves_the_active_mrr(self):
        self.subscribe(['18'])
        before, forecast = self.metrics(), self.report()
        self.assertEqual((before['groups'][0]['mrr'], before['groups'][0]['active'], before['counts']['SUSPENDU']), ('100.00', 1, 0))
        self.decide('SUSPENSION', 0)
        group, counts = self.metrics()['groups'][0], self.metrics()['counts']
        self.assertEqual((group['mrr'], group['arr'], group['active'], group['suspended'], group['mrr_suspended'], group['arr_suspended']),
                         ('0.00', '0.00', 0, 1, '100.00', '1200.00'))
        self.assertEqual((counts['ACTIF'], counts['SUSPENDU']), (0, 1))
        report = self.report()
        self.assertEqual((report['active'], report['mrr'], report['suspended'], report['mrr_suspended'], report['forecast_90']), (0, '0', 1, '100.00', '0'))
        listing = '/api/admin/crm/saas-subscriptions?status='
        self.assertEqual([self.s.ok('GET', listing + x)['total'] for x in ('ACTIF', 'SUSPENDU')], [0, 1])
        self.assertEqual(self.s.ok('GET', listing)['items'][0]['status'], 'SUSPENDU')
        invoice = self.s.ok('GET', '/api/admin/billing/saas-receivables')['items'][0]
        self.assertEqual((invoice['total'], invoice['balance']), ('118.00', '100.00'))  # issued invoices do not move
        self.decide('REACTIVATION', 1)
        after = self.metrics()
        self.assertEqual((after['counts'], after['groups']), (before['counts'], before['groups']))
        self.assertEqual(self.report(), forecast)

    def test_no_new_preparation_while_suspended(self):
        self.subscribe()
        self.decide('SUSPENSION', 0)
        self.s.ok('POST', self.billing, dict(period_start=shift(1)), status=409)
        self.s.ok('POST', self.billing, dict(period_start=shift(-1)), status=201)  # started before the suspension
        flags = {p['period_start']: p['suspended'] for p in self.s.ok('GET', self.billing)['items']}
        self.assertEqual((flags[shift(-1)], flags[shift(1)]), (False, True))
        self.s.ok('POST', self.billing, dict(action='receipt', period_start=shift(-2), reference='R', paid_on=TODAY, amount='118'), status=201)
        self.decide('REACTIVATION', 1)
        self.s.ok('POST', self.billing, dict(period_start=shift(1)), status=201)

    def test_history_stays_true(self):
        self.subscribe()
        with self.s.db() as db, db:
            for version, action, day in ((1, 'SUSPENSION', shift(-2)[:8] + '20'), (2, 'REACTIVATION', shift(-1)[:8] + '10')):
                db.execute("INSERT INTO saas_subscription_events(subscription_id,version,action,evidence,actor,effective_on,previous_end) VALUES(?,?,?,'E','t',?,?)",
                           (self.sub, version, action, day, shift(10)))
        # The period that began inside the closed suspension stays unbillable and is not shown as forgotten billing.
        self.s.ok('POST', self.billing, dict(period_start=shift(-1)), status=409)
        self.assertEqual([self.report(day)['active'] for day in (shift(-2), shift(-1), TODAY)], [1, 0, 1])
        self.assertEqual(Decimal(self.report()['past_unbilled']), 0 if TODAY == shift(0) else 100)


if __name__ == '__main__':
    unittest.main()
