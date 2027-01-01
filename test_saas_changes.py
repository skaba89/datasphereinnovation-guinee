"""Change of offer during a SaaS subscription."""
import unittest
from datetime import date

import crm
from test_business_routes import ZERO, BusinessServer

INPUTS = dict(product_id='makitiplus', currency='EUR', cycle='MONTHLY', quantity=1, unit_price='100', options='0', setup='0', training='0')


def shift(months):
    """First day of the month, some months away from the current one."""
    today = date.today()
    index = today.year * 12 + today.month - 1 + months
    return date(index // 12, index % 12 + 1, 1).isoformat()


class OfferChangeTests(unittest.TestCase):
    def setUp(self):
        self.api = BusinessServer(self)
        self.opportunity = self.new_opportunity('Client SaaS')
        self.current = self.subscribe(self.offer())
        self.path = f'/api/admin/crm/saas-subscriptions/{self.current}/change'

    def new_opportunity(self, title):
        return self.api.ok('POST', '/api/admin/crm', dict(
            company=title, contact='', email='', title=title, mode='CONSEIL', skills='', consultant_id='', next_action='',
            followup='', notes='', status='GAGNE'), status=201)['id']

    def offer(self, accepted=True, opportunity=None, **inputs):
        oid = self.api.ok('POST', '/api/admin/crm/saas-offers', dict(
            opportunity_id=opportunity or self.opportunity, title='Offre', valid_until='2099-12-31', inputs={**INPUTS, **inputs}), status=201)['id']
        for version, action in enumerate(('VALIDEE', 'TRANSMISE', 'ACCEPTEE') if accepted else (), 1):
            self.api.ok('POST', f'/api/admin/crm/saas-offers/{oid}/decision', dict(version=version, action=action, evidence='E'))
        return oid

    def subscribe(self, offer):
        sid = self.api.ok('POST', '/api/admin/crm/saas-subscriptions', dict(
            offer_id=offer, starts_on='2098-01-01', ends_on='2099-01-01', reference='Contrat'), status=201)['id']
        with self.api.db() as db:
            db.execute('UPDATE saas_subscriptions SET starts_on=?,ends_on=? WHERE id=?', (shift(-2), shift(10), sid))
            db.commit()
        return sid

    def change(self, offer, status=201, **values):
        return self.api.ok('POST', self.path, {**dict(version=0, offer_id=offer, effective_on=shift(1), ends_on=shift(10),
                           reference='Avenant 1', evidence='Accord écrit'), **values}, status=status)

    def test_change_links_both_subscriptions_without_churn(self):
        offer = self.offer(unit_price='250')
        options = self.api.ok('GET', self.path)
        self.assertEqual((options['blocked'], [o['id'] for o in options['offers']]), ('', [offer]))
        # On the first of a month, the period ending today is still a valid change date.
        first = shift(0 if date.today().day == 1 else 1)
        self.assertEqual((options['boundaries'][0], options['boundaries'][-1]), (first, shift(9)))
        new = self.change(offer)['id']
        with self.api.db() as db:
            rows = {r[0]: tuple(r)[1:] for r in db.execute('SELECT id,starts_on,ends_on,offer_id FROM saas_subscriptions')}
            self.assertEqual(rows[self.current][:2], (shift(-2), shift(1)))
            self.assertEqual(rows[new], (shift(1), shift(10), offer))
            before, after = (crm.saas_commercial_report(db, day)['items'][0] for day in (date.today().isoformat(), shift(1)))
            self.assertEqual((before['active'], before['mrr'], after['active'], after['mrr']), (1, '100.00', 1, '250.00'))
            self.assertEqual((after['cohort_lost'], after['terminated_30'], after['unrenewed_30'], after['renewed_30']), (0, 0, 0, 1))
            self.assertEqual(db.execute('SELECT count(*) FROM saas_invoice_register').fetchone()[0], 0)
        listed = {x['id']: x for x in self.api.ok('GET', '/api/admin/crm/saas-subscriptions')['items']}
        event = listed[self.current]['lifecycle']['events'][0]
        self.assertEqual((event['action'], event['previous_end'], event['effective_on']), ('CHANGEMENT_OFFRE', shift(10), shift(1)))
        self.assertNotIn('RESILIATION', listed[self.current]['lifecycle']['actions'])
        self.change(self.offer(), status=409, version=1)

    def test_new_cycle_and_new_term(self):
        self.change(self.offer(cycle='ANNUAL', unit_price='900'), status=409)
        self.change(self.offer(cycle='ANNUAL', unit_price='900'), ends_on=shift(13))

    def test_offers_that_do_not_fit(self):
        other = self.new_opportunity('Autre client')
        for name, offer in (('draft', self.offer(accepted=False)), ('currency', self.offer(currency='USD')),
                            ('product', self.offer(product_id='kora-finance')), ('customer', self.offer(opportunity=other)), ('unknown', ZERO)):
            with self.subTest(name):
                self.change(offer, status=409)
        self.assertEqual(self.api.ok('GET', self.path)['offers'], [])

    def test_dates_version_and_prepared_billing(self):
        offer = self.offer()
        for values in (dict(effective_on=shift(0)[:8] + '02'), dict(effective_on=shift(-1)), dict(effective_on=shift(10), ends_on=shift(12)),
                       dict(ends_on=shift(1)), dict(ends_on=shift(5)[:8] + '15'), dict(version=3)):
            with self.subTest(values):
                self.change(offer, status=409, **values)
        for values in (dict(evidence=' '), dict(reference=''), dict(effective_on='demain'), dict(version='0')):
            with self.subTest(values):
                self.change(offer, status=400, **values)
        self.api.ok('POST', f'/api/admin/crm/saas-subscriptions/{self.current}/billing', {'period_start': shift(2)}, status=201)
        self.change(offer, status=409)
        self.assertEqual(self.api.ok('GET', self.path)['boundaries'][0], shift(3))
        with self.api.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM saas_subscription_events').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT count(*) FROM saas_subscriptions').fetchone()[0], 1)
        self.change(offer, effective_on=shift(3))

    def test_suspended_or_terminated_subscription(self):
        offer, decision = self.offer(), f'/api/admin/crm/saas-subscriptions/{self.current}/decision'
        today = date.today().isoformat()
        self.api.ok('POST', decision, dict(version=0, action='SUSPENSION', effective_on=today, evidence='E'))
        self.assertIn('Réactivez', self.change(offer, status=409, version=1)['error'])
        self.api.ok('POST', decision, dict(version=1, action='REACTIVATION', effective_on=today, evidence='E'))
        self.api.ok('POST', decision, dict(version=2, action='RESILIATION', effective_on=shift(5), evidence='E'))
        self.assertIn('résilié', self.change(offer, status=409, version=3)['error'])
        self.api.ok('GET', f'/api/admin/crm/saas-subscriptions/{ZERO}/change', status=404)


if __name__ == '__main__':
    unittest.main()
