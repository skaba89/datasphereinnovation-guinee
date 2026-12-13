"""An overlap is a conflict for one person, never for the whole team."""
import unittest

from test_business_routes import BusinessServer

PATH = '/api/admin/crm/appointments'
SLOT = {'starts': '2099-05-01T09:00:00Z', 'ends': '2099-05-01T10:00:00Z'}


class AppointmentOwnerTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.first, self.second, self.admin = self.s.session('COMMERCIAL'), self.s.session('COMMERCIAL', 'collegue'), self.s.session('ADMIN')
        self.oid = self.s.ok('POST', '/api/admin/crm', dict(company='Client fictif', contact='', email='', title='Opportunité fictive', mode='CONSEIL',
                             skills='', consultant_id='', next_action='', followup='', notes='', status='PROSPECT'), self.first, 201)['id']

    def plan(self, session, status=201, **changes):
        return self.s.ok('POST', PATH, dict(SLOT, opportunity_id=self.oid, title='Réunion fictive') | changes, session, status)

    def listing(self, session):
        return self.s.ok('GET', PATH, session=session)

    def me(self, session):
        return self.listing(session)['me']

    def test_two_people_share_a_slot_and_one_person_does_not(self):
        self.plan(self.first)
        self.plan(self.second)
        self.assertIn('ce responsable', self.plan(self.first, 409, starts='2099-05-01T09:30:00Z', ends='2099-05-01T10:30:00Z')['error'])
        self.plan(self.first, starts='2099-05-01T10:00:00Z', ends='2099-05-01T11:00:00Z')
        # Planning for a colleague checks the colleague's diary.
        self.plan(self.admin, 409, owner_id=self.me(self.first))
        self.plan(self.admin)
        self.plan(self.admin, owner_id='')
        self.plan(self.admin, 409, owner_id='')
        self.assertEqual(len({x['owner'] for x in self.listing(self.first)['items']}), 4)

    def test_owner_must_be_an_enabled_commercial_or_administrator(self):
        project = self.s.session('PROJET')
        for owner in ('PROJET', 'inconnu', None, 3):
            self.plan(self.first, 400, owner_id=owner)
        self.s.ok('GET', PATH, session=project, status=403)
        data = self.listing(self.s.session('DIRECTION'))
        self.assertEqual((data['owners'], data['items']), ([], []))

    def test_appointment_recorded_before_owners_belongs_to_its_author(self):
        with self.s.db() as db, db:
            username = db.execute('SELECT username FROM accounts WHERE id=?', (self.me(self.first),)).fetchone()[0]
            # The positional insert of the previous version must keep working after a rollback.
            for i, actor in enumerate((username, 'bootstrap')):
                db.execute("INSERT INTO appointments VALUES (?,?,'Ancien','2099-05-01T09:00:00+00:00','2099-05-01T10:00:00+00:00','PLANIFIE',1,?)",
                           (f'00000000-0000-4000-8000-00000000000{i}', self.oid, actor))
        self.assertEqual({x['owner'] for x in self.listing(self.first)['items']}, {username, ''})
        self.plan(self.first, 409)
        self.plan(self.second)
        self.plan(self.admin, 409, owner_id='')

    def test_every_appointment_is_reachable(self):
        with self.s.db() as db, db:
            for i in range(60):
                db.execute("INSERT INTO appointments VALUES (?,?,'RDV',?,?,'PLANIFIE',1,'qa')", (f'rdv-{i}', self.oid, f'2099-01-01T{i:02}', f'2099-01-01T{i:02}:30'))
        pages = [self.s.ok('GET', f'{PATH}?page={n}', session=self.first) for n in (1, 2, 3)]
        self.assertEqual([len(p['items']) for p in pages], [25, 25, 10])
        self.assertEqual((len({x['id'] for p in pages for x in p['items']}), pages[0]['total'], pages[0]['opportunities_total']), (60, 60, 1))
        self.s.ok('GET', PATH + '?page=0', session=self.first, status=400)


if __name__ == '__main__':
    unittest.main()
