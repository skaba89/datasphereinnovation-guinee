"""Nobody approves the activity entry they typed, except an administrator who is alone, and that is recorded."""
import unittest

from test_business_routes import BusinessServer


class ActivitySeparationTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.o = self.s.chain('cra')
        self.route = f"/api/admin/missions/{self.o['mission']}/activity"
        self.day = 0

    def submit(self, session=None):
        self.day += 1
        return self.s.ok('POST', self.route, dict(work_date=f'2020-01-{10 + self.day}', worked='1', billable='1', expenses='0', description='Fictif'),
                         session, 201)['id']

    def decide(self, activity, session=None, code=200, decision='VALIDE'):
        return self.s.ok('PATCH', '/api/admin/missions/activity/' + activity, {'status': decision}, session, code)

    def entry(self, activity, session):
        return next(x for x in self.s.ok('GET', self.route, session=session)['items'] if x['id'] == activity)

    def audit(self):
        with self.s.db() as db:
            return [r[0] for r in db.execute("SELECT resource FROM access_events WHERE action='CRA_AUTOVALIDE'")]

    def test_author_cannot_approve_but_may_withdraw(self):
        project, admin = self.s.session('PROJET'), self.s.session('ADMIN')
        for author, other in ((project, admin), (admin, project)):
            mine = self.submit(author)
            self.assertFalse(self.entry(mine, author)['can_approve'])
            self.assertTrue(self.entry(mine, other)['can_approve'])
            self.assertIn('une autre personne', self.decide(mine, author, 403)['error'])
            self.assertEqual(self.entry(mine, author)['status'], 'SOUMIS')
            self.decide(mine, other)
            self.decide(self.submit(author), author, decision='REFUSE')
        self.assertEqual(self.audit(), [])

    def test_single_administrator_is_the_recorded_exception(self):
        admin = self.s.session('ADMIN')
        mine = self.submit(admin)
        self.decide(mine, admin)
        self.assertEqual(self.audit(), [mine])
        self.decide(mine, admin, 409)
        self.s.session('PROJET')
        self.decide(self.submit(admin), admin, 403)
        with self.s.db() as db, db:
            db.execute("UPDATE accounts SET enabled=0 WHERE role='PROJET'")
        self.decide(self.submit(admin), admin)

    def test_project_manager_alone_has_no_exception(self):
        project = self.s.session('PROJET')
        self.decide(self.submit(project), project, 403)

    def test_entry_without_known_author_stays_approvable(self):
        project = self.s.session('PROJET')
        old = self.submit(project)
        with self.s.db() as db, db:
            db.execute('DELETE FROM activity_authors')
        self.assertTrue(self.entry(old, project)['can_approve'])
        self.decide(old, project)

    def test_consultant_entry_is_attributed_to_the_consultant(self):
        consultant = self.s.session('CONSULTANT', consultant=self.o['consultant'])
        own = self.s.ok('POST', '/api/admin/my-activity', dict(mission_id=self.o['mission'], work_date='2020-01-20', worked='1', billable='1',
                        expenses='0', description='Fictif'), consultant, 201)['id']
        with self.s.db() as db:
            self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM activity_authors WHERE activity_id=?', (own,))], [(own, 'CONSULTANT', 'CONSULTANT')])
        self.decide(own, self.s.session('PROJET'))


if __name__ == '__main__':
    unittest.main()
