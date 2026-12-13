"""Converting a request reuses the opportunity already linked to it; the pipeline never counts it twice."""
import unittest
from datetime import date, timedelta

import retention
from test_business_routes import BusinessServer

FORM = dict(nom='Contact fictif', org='Société Énergie fictive', email='reuse@example.invalid', besoin='Mission en régie',
            solution='', message='Besoin fictif', consent=True, website='')


class ConversionReuseTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.commercial = self.s.session('COMMERCIAL')

    def rows(self, query, *values):
        with self.s.db() as db:
            return [tuple(r) for r in db.execute(query, values)]

    def run_sql(self, query, *values):
        with self.s.db() as db, db:
            db.execute(query, values)

    def request(self, **changes):
        rid = self.s.ok('POST', '/api/requests', FORM | changes, status=201)['id']
        self.s.ok('PATCH', '/api/admin/requests/' + rid, dict(status='QUALIFIEE', previous='NOUVELLE'), self.commercial)
        return rid

    def plan(self, rid):
        return next(x for x in self.s.ok('GET', '/api/admin/requests', session=self.commercial)['items'] if x['id'] == rid)['conversion_plan']

    def convert(self, rid, status=201):
        return self.s.ok('POST', f'/api/admin/requests/{rid}/convert', {}, self.commercial, status)

    def opportunities(self):
        return self.rows('SELECT id,status,version,next_action FROM opportunities ORDER BY rowid')

    def test_prospect_moved_by_hand_is_reused_without_going_back(self):
        for status in ('QUALIFIE', 'PROPOSITION', 'NEGOCIATION', 'GAGNE'):
            with self.subTest(status=status):
                rid = self.request(email=status.lower() + '@example.invalid')
                (oid,), = self.rows('SELECT opportunity_id FROM request_leads WHERE request_id=?', rid)
                self.run_sql("UPDATE opportunities SET status=?,next_action='Étape choisie',version=2 WHERE id=?", status, oid)
                self.assertEqual(self.plan(rid), {'action': 'RATTACHER', 'opportunity_id': oid})
                before = self.opportunities()
                self.assertEqual(self.convert(rid)['opportunity_id'], oid)
                self.assertEqual(self.opportunities(), before)
                self.assertEqual(self.convert(rid, 200)['status'], status)
                self.assertIsNone(self.plan(rid))

    def test_promotion_keeps_the_next_step_and_the_organisation_chosen_by_hand(self):
        rid = self.request()
        (oid,), = self.rows('SELECT id FROM opportunities')
        org = self.s.ok('POST', '/api/admin/crm/organizations', dict(name='Groupe Énergie', kind='CLIENT', country='', notes=''),
                        self.commercial, 201)['id']
        self.run_sql('INSERT INTO organization_links VALUES(?,?)', oid, org)
        self.run_sql("UPDATE opportunities SET next_action='Rappeler mardi'")
        self.assertEqual(self.plan(rid)['action'], 'QUALIFIER')
        self.convert(rid)
        self.assertEqual(self.opportunities(), [(oid, 'QUALIFIE', 2, 'Rappeler mardi')])
        self.assertEqual(self.rows('SELECT organization_id FROM organization_links'), [(org,)])
        self.assertEqual(self.rows('SELECT count(*) FROM organizations'), [(1,)])

    def test_several_requests_share_one_opportunity(self):
        first = self.request()
        second, third = self.request(org='SOCIÉTÉ  énergie fictive'), self.request()
        oid = self.convert(second)['opportunity_id']
        self.assertEqual(self.plan(third)['action'], 'RATTACHER')
        self.assertEqual({self.convert(r)['opportunity_id'] for r in (first, third)}, {oid})
        self.assertEqual([(r[0], r[1]) for r in self.opportunities()], [(oid, 'QUALIFIE')])
        self.assertEqual(self.rows('SELECT request_id FROM request_opportunities'), [(first,)])
        self.assertEqual(sorted(self.rows('SELECT request_id FROM request_attachments')), sorted([(second,), (third,)]))
        # An attached request belongs to a commercial file: automatic erasure leaves it alone, as for the first one.
        with self.s.db() as db:
            self.assertEqual(retention.candidates(db, date.today() + timedelta(days=2000), 30), [])

    def test_same_address_for_another_organisation_is_not_attached(self):
        self.request()
        other = self.request(org='Autre société fictive')
        self.assertEqual(self.plan(other), {'action': 'CREER', 'opportunity_id': '', 'other_organization': True})
        created = self.convert(other)['opportunity_id']
        self.assertEqual(len(self.opportunities()), 2)
        self.assertEqual(self.rows('''SELECT g.name FROM organization_links l JOIN organizations g ON g.id=l.organization_id
            WHERE l.opportunity_id=?''', created), [('Autre société fictive',)])

    def test_closed_opportunity_is_not_reopened(self):
        self.request()
        duplicate = self.request()
        self.run_sql("UPDATE opportunities SET status='PERDU'")
        self.assertEqual(self.plan(duplicate)['action'], 'CREER')
        self.convert(duplicate)
        self.assertEqual([r[1] for r in self.opportunities()], ['PERDU', 'QUALIFIE'])


if __name__ == '__main__':
    unittest.main()
