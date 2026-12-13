"""Each role reads the notifications of its own domain only, with matching counts."""
import json
import unittest
import uuid
from pathlib import Path

import notifications
from test_business_routes import BusinessServer

PATH = '/api/admin/notifications'
OWNED = {
    'COMMERCIAL': {'DEMANDE_ECHEANCE', 'DEMANDE_AFFECTATION', 'DEMANDE_RELANCE', 'TACHE_EN_RETARD', 'RELANCE', 'OPPORTUNITE_SANS_SUITE',
                   'RDV_A_CLOTURER', 'DEVIS_VALIDITE', 'DEVIS_SANS_REPONSE', 'CONTRAT_A_ENREGISTRER', 'MISSION_A_CREER', 'TICKET', 'TICKET_MESSAGE', 'TICKET_ROUVERT', 'TICKET_RETARD',
                   'SAAS_RENOUVELLEMENT'},
    'PROJET': {'CONTRAT', 'CRA', 'RENOUVELLEMENT', 'MISSION_A_CREER'},
    'COMPTABLE': {'FACTURE', 'SAAS_FACTURE', 'ECHEANCE_A_FACTURER', 'JALON_A_FACTURER'},
}
AMOUNTS = {'FACTURE', 'SAAS_FACTURE', 'ECHEANCE_A_FACTURER', 'JALON_A_FACTURER'}
KINDS = set().union(*OWNED.values())


class NotificationScopeTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)

    def add(self, kind, entity='x'):
        nid = str(uuid.uuid4())
        with self.s.db() as db, db:
            db.execute('INSERT INTO notifications(id,kind,entity_id,due,priority,label,details) VALUES(?,?,?,?,?,?,?)',
                       (nid, kind, entity, '2026-01-01', 'URGENT', kind, '1234 EUR restant' if kind in AMOUNTS else 'Fictif'))
        return nid

    def read(self, session, state='active'):
        return self.s.ok('GET', f'{PATH}?state={state}', session=session)

    def task(self, owner):
        tid = str(uuid.uuid4())
        with self.s.db() as db, db:
            db.execute("INSERT INTO crm_tasks(id,title,kind,due_date,owner_id,created_by) VALUES(?,'T','APPEL','2026-01-01',?,'qa')", (tid, owner))
        return tid

    def account(self, session):
        return self.s.ok('GET', '/api/admin/crm/tasks', session=session)['me']

    def test_every_kind_reaches_only_its_domain(self):
        ids = {k: self.add(k, self.task('') if k == 'TACHE_EN_RETARD' else 'x') for k in KINDS | {'TYPE_INCONNU'}}
        for role, owned in OWNED.items():
            with self.subTest(role=role):
                session = self.s.session(role)
                data = self.read(session)
                self.assertEqual({x['kind'] for x in data['items']}, owned)
                self.assertEqual((data['total'], data['unread']), (len(owned), len(owned)))
                if role != 'COMPTABLE':
                    self.assertNotIn('1234', json.dumps(data))
                hidden = next(iter(sorted(KINDS - owned)))
                for kind in (hidden, 'TYPE_INCONNU'):
                    self.s.ok('POST', PATH, {'id': ids[kind]}, session, 404)
                self.s.ok('POST', PATH, {'id': ids[min(owned)]}, session)
                data = self.read(session, 'unread')
                self.assertEqual((data['total'], data['unread']), (len(owned) - 1, len(owned) - 1))
        with self.s.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM notification_reads').fetchone()[0], 3)
        for role in ('ADMIN', 'DIRECTION'):
            self.assertEqual(self.read(self.s.session(role))['total'], len(KINDS) + 1)

    def test_commercial_does_not_see_the_items_of_a_colleague(self):
        session, colleague = self.s.session('COMMERCIAL'), self.s.session('COMMERCIAL', 'collegue')
        me, other = self.account(session), self.account(colleague)
        self.assertNotEqual(me, other)
        requests = {}
        for owner in (me, other, ''):
            rid = 'DSIG-' + str(uuid.uuid4())
            requests[owner] = rid
            with self.s.db() as db, db:
                db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES(?,'N','O','a@example.invalid','Formation','','M')", (rid,))
                db.execute("INSERT INTO request_workflow VALUES(?,?,'NORMALE','',1)", (rid, owner))
        mine = {self.add('TACHE_EN_RETARD', self.task(me)), self.add('TACHE_EN_RETARD', self.task('')),
                self.add('DEMANDE_RELANCE', requests[me]), self.add('DEMANDE_RELANCE', requests[''])}
        private = [self.add('TACHE_EN_RETARD', self.task(other)), self.add('DEMANDE_RELANCE', requests[other])]
        data = self.read(session)
        self.assertEqual({x['id'] for x in data['items']}, mine)
        self.assertEqual((data['total'], data['unread']), (4, 4))
        for nid in private:
            self.s.ok('POST', PATH, {'id': nid}, session, 404)
        self.assertLessEqual(set(private), {x['id'] for x in self.read(colleague)['items']})

    def test_run_totals_stay_with_the_full_readers(self):
        from datetime import date
        with self.s.db() as db:
            notifications.run(db, date(2026, 1, 1))
        self.assertEqual(set(self.read(self.s.session('COMPTABLE'))['runs'][0]), {'executed_at', 'status'})
        self.assertIn('active', self.read(self.s.session('DIRECTION'))['runs'][0])

    def test_every_known_kind_has_a_reader(self):
        """A new kind must be given a domain on purpose: the page labels are the list of kinds in use."""
        source = Path('dist/notifications.js').read_text(encoding='utf-8').split('kindLabels={')[1].split('}')[0]
        labels = {part.split(':')[0] for part in source.replace("',", "'\n").splitlines()}
        self.assertEqual(labels, KINDS)
        self.assertEqual({r: set(k) for r, k in notifications.ROLE_KINDS.items()}, OWNED)


if __name__ == '__main__':
    unittest.main()
