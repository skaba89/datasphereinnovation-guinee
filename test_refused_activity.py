"""A refused day can be corrected, approved and billed; nothing else can be overwritten."""
import json
import unittest

from test_business_routes import BusinessServer

OWN = '/api/admin/my-activity'


class RefusedActivityTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.o = self.s.chain('cra')
        self.admin = self.s.session('ADMIN')
        self.route = f"/api/admin/missions/{self.o['mission']}/activity"
        self.half = dict(work_date='2020-01-03', worked='0.5', billable='0.5', expenses='0', description='Saisie erronée')
        self.full = self.half | dict(worked='1', billable='1', description='Saisie corrigée')

    def submit(self, values, status=201):
        return self.s.ok('POST', self.route, values, self.admin, status).get('id')

    def decide(self, activity, decision, status=200):
        self.s.ok('PATCH', '/api/admin/missions/activity/' + activity, {'status': decision}, self.admin, status)

    def rows(self, query, *values):
        with self.s.db() as db:
            return [tuple(r) for r in db.execute(query, values)]

    def day(self):
        return self.rows("SELECT id,worked,status FROM activity WHERE work_date='2020-01-03'")

    def test_refused_day_is_corrected_and_billed(self):
        revenue = lambda: self.s.ok('GET', '/api/admin/missions', session=self.admin)['items'][0]['billable_revenue']
        before = float(revenue())
        refused = self.submit(self.half)
        self.decide(refused, 'REFUSE')
        self.assertEqual(float(revenue()), before)
        corrected = self.submit(self.full)
        self.assertNotEqual(corrected, refused)
        self.assertEqual(self.day(), [(corrected, '1', 'SOUMIS')])
        # A page opened before the correction must not approve values its reader never saw.
        self.decide(refused, 'VALIDE', 409)
        self.assertEqual(float(revenue()), before)
        self.decide(corrected, 'VALIDE')
        self.assertEqual(float(revenue()), before + 500)
        events = [r[0] for r in self.rows('SELECT event FROM mission_events WHERE entity_id=? ORDER BY id', refused)]
        self.assertEqual(events[:2], ['CRA_SOUMIS', 'CRA_REFUSE'])
        name, detail = events[2].split(' ', 1)
        self.assertEqual((name, json.loads(detail)), ('CRA_REMPLACE', dict(
            par=corrected, worked='0.5', billable='0.5', expenses='0', description='Saisie erronée')))

    def test_submitted_or_approved_day_is_never_replaced(self):
        first = self.submit(self.half)
        self.submit(self.full, 409)
        self.assertEqual(self.day(), [(first, '0.5', 'SOUMIS')])
        self.decide(first, 'VALIDE')
        self.submit(self.full, 409)
        self.assertEqual(self.day(), [(first, '0.5', 'VALIDE')])

    def test_invalid_correction_keeps_the_refused_entry(self):
        first = self.submit(self.half)
        self.decide(first, 'REFUSE')
        self.submit(self.full | {'worked': '2'}, 400)
        self.assertEqual(self.day(), [(first, '0.5', 'REFUSE')])

    def test_consultant_corrects_only_their_own_day(self):
        with self.s.db() as db, db:
            db.execute("INSERT INTO mission_members SELECT ?,'other'", (self.o['mission'],))
            db.execute("INSERT INTO activity(id,mission_id,consultant_id,work_date,worked,billable,expenses,description,status) "
                       "VALUES('theirs',?,'other','2020-01-03','0.5','0.5','0','x','REFUSE')", (self.o['mission'],))
        own = self.s.session('CONSULTANT', 'own')
        with self.s.db() as db, db:
            db.execute("UPDATE accounts SET consultant_id=? WHERE username='own'", (self.o['consultant'],))
        mine = self.s.ok('POST', OWN, self.half | {'mission_id': self.o['mission']}, own, 201)['id']
        self.decide(mine, 'REFUSE')
        corrected = self.s.ok('POST', OWN, self.full | {'mission_id': self.o['mission']}, own, 201)['id']
        self.assertEqual(sorted(self.day()), sorted([('theirs', '0.5', 'REFUSE'), (corrected, '1', 'SOUMIS')]))


if __name__ == '__main__':
    unittest.main()
