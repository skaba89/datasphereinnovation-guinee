"""Reminders for unfinished sales steps, and refusal of duplicate opportunities."""
import unittest
from datetime import date, timedelta

import commercial_followups
import notifications
from test_business_routes import BusinessServer


class CommercialFollowupTests(unittest.TestCase):
    def setUp(self):
        self.api = BusinessServer(self)
        self.today = date.today()

    def opportunity(self, title, status=201, **changes):
        fields = dict(company='Client fictif', contact='', email='client@example.invalid', title=title, mode='REGIE', skills='',
                      consultant_id='', next_action='', followup='', notes='', status='PROPOSITION')
        return self.api.ok('POST', '/api/admin/crm', {**fields, **changes}, status=status).get('id')

    def quote(self, opportunity):
        return self.api.ok('POST', '/api/admin/quotes', dict(
            opportunity_id=opportunity, title='Devis fictif', scope='S', mode='REGIE', currency='EUR', days='10', rate='500',
            daily_cost='300', expenses='0', fixed_price='0', status='PROPOSE', valid_until='2099-12-31', terms='T'), status=201)['id']

    def step(self, quote, action):
        self.api.ok('POST', f'/api/admin/quotes/{quote}/transmission', dict(version=1, action=action, evidence='E'))

    def due(self, days):
        with self.api.db() as db:
            return {(x['kind'], x['id']) for x in commercial_followups.reminders(db, self.today + timedelta(days=days))}

    def test_each_step_is_reminded_until_it_is_recorded(self):
        opportunity = self.opportunity('Étapes')
        self.assertEqual(self.due(5), set())
        self.assertEqual(self.due(9), {('OPPORTUNITE_SANS_SUITE', opportunity)})
        quote = self.quote(opportunity)
        self.step(quote, 'TRANSMIS')
        self.assertEqual(self.due(5), set())
        self.assertEqual(self.due(9), {('DEVIS_SANS_REPONSE', quote)})
        self.step(quote, 'ACCEPTE')
        self.assertIn(('CONTRAT_A_ENREGISTRER', quote), self.due(9))
        self.assertNotIn(('DEVIS_SANS_REPONSE', quote), self.due(9))
        self.api.ok('POST', f'/api/admin/quotes/{quote}/contract',
                    dict(version=2, reference='C-1', signed_date='2020-01-01', evidence='E'), status=201)
        self.assertIn(('MISSION_A_CREER', quote), self.due(9))
        self.assertNotIn(('CONTRAT_A_ENREGISTRER', quote), self.due(9))

    def test_finished_cycle_and_refused_quote_are_silent(self):
        self.api.chain('complet')
        self.assertEqual(self.due(30), set())
        quote = self.quote(self.opportunity('Refus', followup=self.today.isoformat()))
        self.step(quote, 'TRANSMIS')
        self.step(quote, 'REFUSE')
        self.assertEqual(self.due(30), set())

    def test_task_or_past_appointment(self):
        opportunity = self.opportunity('Rendez-vous')
        meeting = self.api.ok('POST', '/api/admin/crm/appointments', dict(
            opportunity_id=opportunity, title='Cadrage', starts='2030-01-02T09:00:00+00:00', ends='2030-01-02T10:00:00+00:00'), status=201)['id']
        with self.api.db() as db:
            for day, expected in (('2030-01-02', []), ('2030-01-03', [('RDV_A_CLOTURER', meeting, '2030-01-03')])):
                found = commercial_followups.reminders(db, date.fromisoformat(day))
                self.assertEqual([(x['kind'], x['id'], x['due']) for x in found], expected)
        self.api.ok('PATCH', '/api/admin/crm/appointments/' + meeting, dict(status='TERMINE', version=1))
        self.assertEqual(self.due(9), {('OPPORTUNITE_SANS_SUITE', opportunity)})
        self.api.ok('POST', '/api/admin/crm/tasks', dict(title='Rappeler', kind='APPEL', due_date='2099-01-01',
                    opportunity_id=opportunity, owner_id=''), status=201)
        self.assertEqual(self.due(9), set())

    def test_daily_run_notifies_once_and_queues_no_email(self):
        quote = self.quote(self.opportunity('Quotidien'))
        self.step(quote, 'TRANSMIS')
        with self.api.db() as db:
            for days in (9, 10):
                notifications.run(db, self.today + timedelta(days=days))
            rows = db.execute("SELECT entity_id,active FROM notifications WHERE kind='DEVIS_SANS_REPONSE'").fetchall()
            self.assertEqual([tuple(row) for row in rows], [(quote, 1)])
            self.assertEqual(db.execute('SELECT count(*) FROM contact_mail').fetchone()[0], 0)
        self.step(quote, 'REFUSE')
        with self.api.db() as db:
            notifications.run(db, self.today + timedelta(days=11))
            self.assertEqual(db.execute("SELECT active FROM notifications WHERE kind='DEVIS_SANS_REPONSE'").fetchone()[0], 0)

    def test_duplicate_opportunity_is_refused(self):
        self.opportunity('Projet Data')
        self.opportunity(' projet DATA ', email='CLIENT@example.invalid', status=409)
        self.opportunity('Autre projet')
        self.opportunity('Projet Data', email='autre@example.invalid')
        self.opportunity('Sans adresse', email='')
        self.opportunity('Sans adresse', email='', company='CLIENT FICTIF', status=409)
        with self.api.db() as db:
            db.execute("UPDATE opportunities SET status='PERDU' WHERE title='Projet Data'")
            db.commit()
        self.opportunity('Projet Data')

    def test_same_name_in_two_organisations_is_not_a_duplicate(self):
        first, second = (self.api.ok('POST', '/api/admin/crm/organizations', dict(name=name, kind='CLIENT', country='', notes=''),
                                     status=201)['id'] for name in ('Homonyme A', 'Homonyme B'))
        self.opportunity('Mission', email='', organization_id=first)
        self.opportunity('Mission', email='', organization_id=second)
        self.opportunity('Mission', email='', organization_id=first, status=409)
        self.opportunity('Mission', email='', status=409)


if __name__ == '__main__':
    unittest.main()
