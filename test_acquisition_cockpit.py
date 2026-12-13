"""V295: acquisition cockpit, over the real HTTP server and a temporary SQLite file."""
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import contact_import
import server
from test_business_routes import BusinessServer

ROOT = Path(__file__).resolve().parent
PATH = '/api/admin/crm/acquisition'


class CockpitTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.today = datetime.now(timezone.utc).date()

    def submit(self, age=0, **changes):
        server.RATE.clear()
        payload = dict(nom='Contact fictif', org='Organisation fictive', email='lead@example.invalid', besoin='Mission en régie', solution='',
                       message='Besoin fictif', consent=True, website='') | changes
        code, body = self.s.call('POST', '/api/requests', payload)
        self.assertEqual(code, 201, body)
        rid = json.loads(body)['id']
        if age:
            with self.s.db() as db, db:
                db.execute("UPDATE requests SET created_at=datetime(created_at,?) WHERE id=?", (f'-{age} days', rid))
        return rid

    def opportunity(self, rid):
        with self.s.db() as db:
            return db.execute('SELECT opportunity_id FROM request_leads WHERE request_id=?', (rid,)).fetchone()[0]

    def status(self, rid, new, previous='NOUVELLE'):
        self.s.ok('PATCH', '/api/admin/requests/' + rid, dict(status=new, previous=previous))

    def move(self, oid, status):
        row = next(x for x in self.s.ok('GET', '/api/admin/crm?page_size=50')['items'] if x['id'] == oid)
        body = {k: row[k] for k in ('company', 'contact', 'email', 'title', 'mode', 'skills', 'consultant_id', 'next_action', 'followup', 'notes')}
        self.s.ok('PATCH', '/api/admin/crm/' + oid, body | dict(status=status, version=row['version']))

    def quote(self, oid, tag, currency='EUR', sign=True, status='PROPOSE'):
        qid = self.s.ok('POST', '/api/admin/quotes', dict(opportunity_id=oid, title='Q ' + tag, scope='S', mode='FORFAIT', currency=currency, days='1', rate='0',
                        daily_cost='0', expenses='0', fixed_price='1000', status=status, valid_until='2099-12-31', terms='T'), status=201)['id']
        if sign:
            for action in ('TRANSMIS', 'ACCEPTE'):
                self.s.ok('POST', f'/api/admin/quotes/{qid}/transmission', dict(version=1, action=action, evidence='E'))
            self.s.ok('POST', f'/api/admin/quotes/{qid}/contract', dict(version=2, reference='C-' + tag, signed_date='2026-01-01', evidence='E'), status=201)

    def read(self, query='', session=None):
        return self.s.ok('GET', PATH + query, session=session)

    def counts(self, data):
        return {c['key']: c['value'] for c in data['counts']}

    def rates(self, data):
        for r in data['rates']:
            self.assertLessEqual(r['numerator'], r['denominator'], r['key'])
            self.assertEqual(r['percent'] is None, r['denominator'] == 0, r['key'])
            if r['percent'] is not None:
                self.assertTrue(0 <= r['percent'] <= 100)
        return {r['key']: (r['numerator'], r['denominator'], r['percent']) for r in data['rates']}

    def test_empty_database_has_null_rates(self):
        data = self.read()
        self.assertEqual(set(self.counts(data).values()), {0})
        self.assertEqual({r[2] for r in self.rates(data).values()}, {None})
        self.assertEqual(data['delay'] | {'definition': ''}, {'definition': '', 'treated': 0, 'untreated': 0, 'median_hours': None})
        self.assertEqual((data['by_need'], data['by_sector']['items'], data['signed_amounts']), ([], [], []))
        self.assertEqual(data['period'], {'from': (self.today - timedelta(days=89)).isoformat(), 'to': self.today.isoformat(), 'timezone': 'UTC', 'max_days': 366})

    def test_full_funnel(self):
        won = self.submit(email='a@example.invalid', besoin='Demande de démonstration', solution='MineFleet360')
        lost = self.submit(email='b@example.invalid', besoin='Data & IA')
        self.submit(email='c@example.invalid', besoin='Data & IA')
        self.submit(email='c@example.invalid', besoin='Formation')  # attached to the open prospect of c
        self.submit(email='cv@example.invalid', besoin='Candidature spontanée')
        self.status(won, 'QUALIFIEE')
        self.s.ok('POST', f'/api/admin/requests/{won}/convert', status=201)
        meeting = dict(opportunity_id=self.opportunity(won), title='Cadrage', starts='2026-01-05T10:00:00+00:00', ends='2026-01-05T11:00:00+00:00')
        self.s.ok('POST', '/api/admin/crm/appointments', meeting, status=201)
        cancelled = self.s.ok('POST', '/api/admin/crm/appointments', meeting | dict(
            opportunity_id=self.opportunity(lost), starts='2026-01-06T10:00:00+00:00', ends='2026-01-06T11:00:00+00:00'), status=201)['id']
        self.s.ok('PATCH', '/api/admin/crm/appointments/' + cancelled, dict(status='ANNULE', version=1))
        self.quote(self.opportunity(won), 'one')
        self.quote(self.opportunity(won), 'two', 'GNF')
        self.quote(self.opportunity(lost), 'draft', sign=False, status='BROUILLON')
        self.move(self.opportunity(lost), 'PERDU')
        before = self.s.fingerprint()
        data = self.read()
        self.assertEqual(self.s.fingerprint(), before)
        self.assertEqual(self.counts(data), {'requests': 4, 'prospects': 3, 'qualified': 1, 'appointments': 1, 'quotes': 1, 'contracts': 1, 'lost': 1})
        rates = self.rates(data)
        self.assertEqual(rates['request_to_prospect'], (3, 4, 75.0))
        self.assertEqual(rates['prospect_to_contract'], (1, 3, 33.3))
        self.assertEqual(rates['quote_to_contract'], (1, 1, 100.0))
        self.assertEqual((data['attached_requests'], data['applications_excluded']), (1, 1))
        # Two currencies stay apart and nothing sums them.
        self.assertEqual(data['signed_amounts'], [{'currency': 'EUR', 'contracts': 1, 'amount': '1000.00'}, {'currency': 'GNF', 'contracts': 1, 'amount': '1000'}])
        self.assertNotIn('2000', json.dumps(data))
        self.assertEqual({x['label']: (x['requests'], x['prospects'], x['lost']) for x in data['by_need']},
                         {'Data & IA': (2, 2, 1), 'Demande de démonstration': (1, 1, 0), 'Formation': (1, 0, 0)})
        self.assertEqual({x['label']: x['requests'] for x in data['by_sector']['items']}, {'Mines & flotte': 1, 'Non renseigné': 3})
        self.assertEqual(data['by_sector']['items'][-1]['label'], 'Non renseigné')
        self.assertEqual((data['delay']['treated'], data['delay']['untreated']), (1, 3))

    def test_one_request_with_two_prospects_keeps_rates_below_100(self):
        rid = self.submit()
        self.move(self.opportunity(rid), 'PERDU')  # a lost prospect is not reopened: the conversion creates a second one
        self.status(rid, 'QUALIFIEE')
        self.s.ok('POST', f'/api/admin/requests/{rid}/convert', status=201)
        data = self.read()
        self.assertEqual((self.counts(data)['requests'], self.counts(data)['prospects']), (1, 2))
        self.assertEqual(self.rates(data)['request_to_prospect'], (1, 1, 100.0))

    def test_lost_after_qualification_stays_qualified(self):
        oid = self.opportunity(self.submit())
        self.move(oid, 'PROPOSITION')
        self.move(oid, 'PERDU')
        counts = self.counts(self.read())
        self.assertEqual((counts['qualified'], counts['lost']), (1, 1))

    def test_period_selects_the_cohort_by_reception_day(self):
        old = self.submit(age=100, email='old@example.invalid')
        self.move(self.opportunity(old), 'QUALIFIE')  # an event of today never enters a cohort received before
        self.submit(age=10, email='new@example.invalid')
        self.assertEqual(self.counts(self.read())['requests'], 1)
        self.assertEqual(self.counts(self.read())['qualified'], 0)
        day = (self.today - timedelta(days=100)).isoformat()
        data = self.read(f'?from={day}&to={day}')
        self.assertEqual((self.counts(data)['requests'], self.counts(data)['qualified']), (1, 1))

    def test_period_bounds(self):
        day = lambda n: (self.today - timedelta(days=n)).isoformat()
        self.read(f'?from={day(365)}&to={day(0)}')
        for query in (f'?from={day(366)}&to={day(0)}', f'?from={day(1)}&to={day(-1)}', f'?from={day(0)}&to={day(1)}', f'?from={day(1)}', f'?to={day(1)}',
                      '?from=&to=', '?from=x&to=y', '?from=20260101&to=20260102', f'?from={day(1)}&from={day(1)}&to={day(0)}', f'?from={day(1)}&to={day(0)}&x=1',
                      '?period=90', "?from=2026-01-01'--&to=2026-01-02"):
            with self.subTest(query=query):
                self.read_error(query)

    def read_error(self, query):
        self.s.ok('GET', PATH + query, status=400)

    def test_delay_is_the_median_to_the_first_status_change(self):
        for hours, tag in ((2, 'a'), (4, 'b'), (30, 'c')):
            rid = self.submit(email=tag + '@example.invalid')
            self.status(rid, 'EN_COURS')
            self.status(rid, 'GAGNEE', 'EN_COURS')
            with self.s.db() as db, db:
                first, last = [r[0] for r in db.execute('SELECT id FROM request_events WHERE request_id=? ORDER BY id', (rid,))]
                db.execute('UPDATE request_events SET created_at=datetime((SELECT created_at FROM requests WHERE id=?),?) WHERE id=?', (rid, f'+{hours} hours', first))
                db.execute("UPDATE request_events SET created_at=datetime('now','+60 days') WHERE id=?", (last,))
        self.submit(email='d@example.invalid')
        delay = self.read()['delay']
        self.assertEqual((delay['median_hours'], delay['treated'], delay['untreated']), (4.0, 3, 1))

    def test_erased_request_stays_counted_without_personal_data(self):
        rid = self.submit(org='Société Secrète', nom='Nom Secret', solution='MineFleet360', besoin='Demande de démonstration')
        self.s.ok('POST', f'/api/admin/requests/{rid}/erase')
        data = self.read()
        self.assertEqual((self.counts(data)['requests'], self.counts(data)['prospects']), (1, 1))
        self.assertEqual([x['label'] for x in data['by_sector']['items']], ['Non renseigné'])
        self.assertNotIn('Secr', json.dumps(data, ensure_ascii=False))

    def test_origin_is_unknown_when_not_recorded(self):
        self.submit()
        with self.s.db() as db, db:
            db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES('legacy','N','O','e@example.invalid','Formation','','M')")
        self.s.ok('POST', '/api/admin/crm', dict(company='Saisie', contact='', email='', title='T', mode='FORFAIT', skills='', consultant_id='',
                  next_action='', followup='', notes='', status='PROSPECT'), status=201)
        data = self.read()
        self.assertEqual({x['label']: x['requests'] for x in data['origin']['items']}, {'Site public': 0, 'Formulaire de l’application': 1, 'Inconnue': 1})
        self.assertEqual((data['origin']['detail_recorded'], data['origin']['manual_opportunities']), (False, 1))
        self.assertEqual(self.counts(data)['prospects'], 1)

    def test_public_site_transfer_is_its_own_channel_at_its_reception_day(self):
        received = self.today - timedelta(days=5)
        item = dict(id='11111111-1111-4111-8111-111111111111', created_at=f'{received} 10:00:00', besoin='Demande de devis', language='fr', nom='Contact fictif',
                    org='Organisation fictive', email='public@example.invalid', telephone='', solution='', message='Besoin fictif')
        with self.s.db() as db, db:
            self.assertEqual(contact_import.import_item(db, item), 'IMPORTED')
        self.submit()
        data = self.read()
        self.assertEqual({x['label']: x['requests'] for x in data['origin']['items']}, {'Site public': 1, 'Formulaire de l’application': 1, 'Inconnue': 0})
        self.assertEqual(self.counts(data)['prospects'], 2)
        data = self.read(f'?from={received}&to={received}')
        self.assertEqual([x['requests'] for x in data['origin']['items']], [1, 0, 0])
        row = next(x for x in self.s.ok('GET', '/api/admin/requests')['items'] if x['id'] == item['id'])
        self.assertEqual((row['lead_score']['score'], row['lead_score']['documented']), (25, 25))

    def test_roles_and_anonymous(self):
        for role, code in (('ADMIN', 200), ('DIRECTION', 200), ('COMMERCIAL', 200), ('RH', 403), ('PROJET', 403), ('CONTROLE', 403),
                           ('COMPTABLE', 403), ('AUDITEUR', 403), ('CONSULTANT', 403), ('CLIENT', 403)):
            with self.subTest(role=role):
                self.assertEqual(self.s.call('GET', PATH, session=self.s.session(role))[0], code)
        self.assertEqual(self.s.call('GET', PATH)[0], 401)
        for method in ('POST', 'PATCH'):
            self.assertEqual(self.s.call(method, PATH, {}, self.s.sessions['ADMIN'])[0], 404)


class PublishedFilesTests(unittest.TestCase):
    def test_new_files_are_served_and_never_build_html_from_data(self):
        s = BusinessServer(self)
        for name in ('lead-score.js', 'acquisition.js', 'acquisition.css'):
            self.assertEqual(s.call('GET', '/' + name)[0], 200)
        for name in ('lead-score.js', 'acquisition.js'):
            text = (ROOT / 'dist' / name).read_text(encoding='utf-8')
            self.assertIsNone(re.search(r'innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|\.style\b|setAttribute\(.style', text))
        for page, scripts in (('crm.html', ('lead-score.js', 'acquisition.js')), ('admin.html', ('lead-score.js',))):
            text = (ROOT / 'dist' / page).read_text(encoding='utf-8')
            for script in scripts:
                self.assertIn(f'<script src="{script}" defer></script>', text)
            self.assertIsNone(re.search(r'<script(?![^>]*\bsrc=)|\son[a-z]+=|\sstyle=', text))
        # The score helper must be defined before the page scripts that call it.
        crm = (ROOT / 'dist/crm.html').read_text(encoding='utf-8')
        self.assertLess(crm.index('lead-score.js'), crm.index('"crm.js"'))


if __name__ == '__main__':
    unittest.main()
