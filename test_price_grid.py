"""Internal price grid: proposal, administrator decision, overlap and comparison with draft offers."""
import threading
import unittest

from test_business_routes import BusinessServer

PATH = '/api/admin/crm/price-grid'
LINE = dict(product_id='makitiplus', label='Standard', currency='EUR', cycle='MONTHLY', unit_price='20', setup='100',
            training='0', valid_from='2020-01-01', valid_until='2099-12-31')


class PriceGridTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.sales = self.s.session('COMMERCIAL')

    def propose(self, status=201, **over):
        return self.s.ok('POST', PATH, LINE | over, self.sales, status).get('id')

    def decide(self, ident, action='VALIDEE', state='PROPOSEE', status=200, session=None):
        return self.s.ok('POST', f'{PATH}/{ident}/decision', dict(state=state, action=action, reason='Motif QA'), session, status)

    def items(self):
        return self.s.ok('GET', PATH, session=self.sales)['items']

    def test_only_an_administrator_makes_a_price_usable(self):
        ident = self.propose()
        self.assertEqual((self.items()[0]['state'], self.items()[0]['usable'], self.items()[0]['actions']), ('PROPOSEE', False, []))
        self.decide(ident, status=403, session=self.sales)
        self.decide(ident)
        line = self.items()[0]
        self.assertEqual((line['state'], line['usable'], line['unit_price'], line['product']), ('VALIDEE', True, '20.00', 'MakitiPlus'))
        self.assertEqual([(h['state'], h['actor']) for h in line['history']][0], ('PROPOSEE', 'COMMERCIAL'))
        self.decide(ident, status=409)
        self.decide(ident, 'RETIREE', 'VALIDEE')
        self.assertFalse(self.items()[0]['usable'])
        self.decide(ident, 'VALIDEE', 'RETIREE', 409)

    def test_invalid_lines(self):
        for over in (dict(unit_price='0'), dict(unit_price='-1'), dict(unit_price='NaN'), dict(unit_price='1.001'), dict(setup=''),
                     dict(currency='GNF', unit_price='10.5'), dict(currency='CHF'), dict(cycle='WEEKLY'), dict(product_id='absent'),
                     dict(label=' '), dict(label='x' * 81), dict(valid_until='2020-06-01'), dict(valid_from='2099-12-31', valid_until='2099-01-01'),
                     dict(valid_from='01/01/2020'), dict(extra='x'), dict(label=1)):
            with self.subTest(over=over):
                self.propose(400, **over)
        self.assertEqual(self.items(), [])
        for query in ('?page=0', '?page=x', '?page=1&page=2', '?q=x'):
            self.s.ok('GET', PATH + query, session=self.sales, status=400)

    def test_validated_periods_never_overlap(self):
        first = self.propose(valid_until='2098-12-31')
        self.decide(first)
        clash = self.propose(label='STANDARD', valid_from='2098-12-31')
        self.decide(clash, status=409)
        for over in (dict(valid_from='2099-01-01'), dict(label='Premium'), dict(currency='GNF'), dict(cycle='ANNUAL')):
            self.decide(self.propose(**over))
        self.decide(first, 'RETIREE', 'VALIDEE')
        self.decide(self.propose(valid_until='2098-12-31'))

    def test_concurrent_validations_keep_one_price(self):
        codes, lines = [], [self.propose() for _ in range(4)]

        def send(ident):
            codes.append(self.s.call('POST', f'{PATH}/{ident}/decision', dict(state='PROPOSEE', action='VALIDEE', reason='R'), admin=True)[0])
        threads = [threading.Thread(target=send, args=(x,)) for x in lines]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(codes), [200, 409, 409, 409])

    def test_draft_offer_is_compared_with_the_grid(self):
        opportunity = self.s.chain('grid')['opportunity']
        inputs = dict(product_id='makitiplus', currency='EUR', cycle='MONTHLY', quantity=5, unit_price='20', options='0', setup='100', training='0')

        def offer(**over):
            self.s.ok('POST', '/api/admin/crm/saas-offers', dict(opportunity_id=opportunity, title='Offre', valid_until='2099-12-31',
                                                                inputs=inputs | over), self.sales, 201)

        def checks():
            return sorted(o['price_check']['status'] for o in self.s.ok('GET', '/api/admin/crm/saas-offers', session=self.sales)['items'])
        offer()
        offer(unit_price='15')
        self.assertEqual(checks(), ['HORS_GRILLE', 'HORS_GRILLE'])
        ident = self.propose()
        self.assertEqual(checks(), ['HORS_GRILLE', 'HORS_GRILLE'])
        self.decide(ident)
        self.assertEqual(checks(), ['CONFORME', 'ECART'])


if __name__ == '__main__':
    unittest.main()
