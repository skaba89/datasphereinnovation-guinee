"""Concurrency, persistence, session and abuse controls over real HTTP and real SQLite."""
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import authentication
import server
import test_business_routes as routes

FORM = dict(nom='Test', org='Organisation fictive', email='qa@example.invalid', besoin='Demande de devis',
            message='Essai', consent=True)
TOTP_FREE = {'DSIG_MFA_REQUIRED_ROLES': ''}


def race(count, function):
    """Run function(i) in threads released together; returns the results in order."""
    barrier, results = threading.Barrier(count), [None] * count

    def run(i):
        barrier.wait()
        results[i] = function(i)
    threads = [threading.Thread(target=run, args=(i,)) for i in range(count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


class Base(unittest.TestCase):
    def setUp(self):
        self.s = routes.BusinessServer(self)

    def rows(self, sql, *args):
        with self.s.db() as db:
            return db.execute(sql, args).fetchall()

    def race(self, method, path, payload, count=4, **extra):
        return sorted(r[0] for r in race(count, lambda i: self.s.call(
            method, path, payload(i) if callable(payload) else payload, admin=True, **extra)))


class ConcurrencyTests(Base):
    def setUp(self):
        super().setUp()
        self.o = self.s.chain('cc')

    def test_double_payment(self):
        path, pay = '/api/admin/billing/payments', dict(invoice_id=self.o['invoice'], reference='P', amount='400', paid_date='2020-02-01')
        self.assertEqual(self.race('POST', path, lambda i: pay | {'reference': f'P{i}'}), [201, 409, 409, 409])
        self.assertEqual([r[0] for r in self.rows('SELECT amount FROM payments')], ['400'])
        self.assertEqual(self.rows("SELECT count(*) FROM billing_events WHERE event='PAIEMENT_ENREGISTRE'"), [(1,)])

    def test_partial_payments_never_exceed_the_invoice(self):
        pay = dict(invoice_id=self.o['invoice'], amount='150', paid_date='2020-02-01')
        codes = self.race('POST', '/api/admin/billing/payments', lambda i: pay | {'reference': f'P{i}'}, 6)
        self.assertEqual(codes, [201, 201, 409, 409, 409, 409])

    def test_same_payment_reference_once(self):
        pay = dict(invoice_id=self.o['invoice'], reference='SAME', amount='10', paid_date='2020-02-01')
        self.assertEqual(self.race('POST', '/api/admin/billing/payments', pay), [201, 409, 409, 409])

    def test_references_differing_only_by_case_are_duplicates(self):
        known = self.rows('SELECT reference FROM invoices')[0][0]
        self.assertNotEqual(known, known.swapcase())
        inv = dict(mission_id=self.o['mission'], reference=known.swapcase(), amount='1', due_date='2020-02-01')
        pay = dict(invoice_id=self.o['invoice'], reference='Vir-9', amount='10', paid_date='2020-02-01')
        self.assertEqual(self.s.call('POST', '/api/admin/billing/invoices', inv, admin=True)[0], 409)
        self.assertEqual(self.s.call('POST', '/api/admin/billing/payments', pay, admin=True)[0], 201)
        code, body = self.s.call('POST', '/api/admin/billing/payments', pay | {'reference': 'VIR-9'}, admin=True)
        self.assertEqual((code, json.loads(body)['error']), (409, 'Référence déjà enregistrée.'))
        self.assertEqual(self.rows('SELECT count(*) FROM invoices'), [(1,)])
        self.assertEqual(self.rows('SELECT count(*) FROM payments'), [(1,)])

    def test_invoice_ceiling(self):
        inv = dict(mission_id=self.o['mission'], amount='100', due_date='2020-02-01')
        self.assertEqual(self.race('POST', '/api/admin/billing/invoices', lambda i: inv | {'reference': f'X{i}'}), [201, 409, 409, 409])

    def test_lost_updates_are_refused(self):
        org = '/api/admin/crm/organizations/' + self.o['organization']
        payload = lambda i: dict(name=f'Name {i}', kind='CLIENT', country='', notes='', version=1)
        self.assertEqual(self.race('PATCH', org, payload), [200, 409, 409, 409])
        self.assertEqual(self.rows('SELECT version FROM organizations'), [(2,)])
        crm = dict(company='C', contact='', email='', title='T', mode='REGIE', skills='', consultant_id='', next_action='',
                   followup='', notes='', status='GAGNE', version=1)
        self.assertEqual(self.race('PATCH', '/api/admin/crm/' + self.o['opportunity'], lambda i: crm | {'notes': str(i)}), [200, 409, 409, 409])
        self.assertEqual(self.rows('SELECT version FROM opportunities'), [(2,)])
        profile = dict(name='N', email='n@example.invalid', role='R', skills='S', location='', experience='', availability='',
                       notes='', status='DISPONIBLE', version=1)
        self.assertEqual(self.race('PATCH', '/api/admin/consultants/' + self.o['consultant'], profile), [200, 409, 409, 409])

    def test_single_decision_contract_and_activity(self):
        quote = dict(opportunity_id=self.o['opportunity'], title='Q', scope='S', mode='REGIE', currency='EUR', days='1', rate='5', daily_cost='3',
                     expenses='0', fixed_price='0', status='PROPOSE', valid_until='2099-12-31', terms='T')
        path = '/api/admin/quotes/' + self.s.ok('POST', '/api/admin/quotes', quote, status=201)['id']
        send = dict(version=1, action='TRANSMIS', evidence='E')
        self.assertEqual(self.race('POST', path + '/transmission', send), [200, 409, 409, 409])
        self.assertEqual(self.race('POST', path + '/transmission', lambda i: send | {'action': 'ACCEPTE' if i % 2 else 'REFUSE'}), [200, 409, 409, 409])
        status = self.rows("SELECT status FROM quotes WHERE title='Q'")[0][0]
        self.assertEqual(self.rows('SELECT decision FROM quote_decisions WHERE quote_id=?', path.rsplit('/', 1)[1]), [(status,)])
        entry = dict(work_date='2020-01-05', worked='1', billable='1', expenses='0', description='D')
        self.assertEqual(self.race('POST', f"/api/admin/missions/{self.o['mission']}/activity", entry), [201, 409, 409, 409])

    def test_renewal_decided_once(self):
        path = f"/api/admin/missions/{self.o['mission']}/renewals"
        project = self.s.session('PROJET')
        ask = dict(new_end='2021-06-30', reference='R', reason='R')
        self.assertEqual(sorted(r[0] for r in race(3, lambda i: self.s.call('POST', path, ask, project))), [201, 409, 409])
        rid = self.rows('SELECT id FROM contract_renewals')[0][0]
        self.assertEqual(self.race('PATCH', f'{path}/{rid}', {'status': 'VALIDE'}), [200, 409, 409, 409])
        self.assertEqual(self.rows('SELECT end_date FROM missions'), [('2021-06-30',)])

    def test_document_stored_once(self):
        import base64
        doc = dict(category='CONTRAT', entity_id=self.o['mission'], title='D', content=base64.b64encode(b'%PDF-1.4\nq\n%%EOF').decode())
        self.assertEqual(self.race('POST', '/api/admin/documents', doc, 3), [201, 409, 409])


class RequestConcurrencyTests(Base):
    def test_double_conversion_and_status(self):
        rid = self.s.ok('POST', '/api/requests', FORM, status=201)['id']
        path = '/api/admin/requests/' + rid
        self.assertEqual(self.race('PATCH', path, dict(status='QUALIFIEE', previous='NOUVELLE')), [200, 409, 409, 409])
        self.assertEqual(self.race('POST', path + '/convert', {}), [200, 200, 200, 201])
        for table in ('opportunities', 'organizations', 'organization_links', 'request_opportunities'):
            self.assertEqual(self.rows('SELECT count(*) FROM ' + table), [(1,)], table)
        self.assertEqual(self.rows("SELECT count(*) FROM access_events WHERE action='DEMANDE_CONVERTIE'"), [(1,)])
        self.assertEqual(self.rows('SELECT count(*) FROM request_events'), [(1,)])

    def test_workflow_revision(self):
        path = '/api/admin/requests/' + self.s.ok('POST', '/api/requests', FORM, status=201)['id'] + '/workflow'
        body = dict(owner_id='', priority='HAUTE', due_date='', revision=1)
        self.assertEqual(self.race('PATCH', path, lambda i: body | {'note': f'n{i}'}), [200, 409, 409, 409])

    def test_prospect_conversion_once(self):
        rid = self.s.ok('POST', '/api/requests', FORM, status=201)['id']
        self.s.ok('PATCH', '/api/admin/requests/' + rid, dict(status='QUALIFIEE', previous='NOUVELLE'))
        self.s.ok('POST', f'/api/admin/requests/{rid}/convert', {}, status=201)
        with self.s.db() as db, db:
            db.execute("UPDATE opportunities SET status='GAGNE'")
        org = self.rows('SELECT id,version FROM organizations')[0]
        self.assertEqual(self.race('POST', f'/api/admin/crm/organizations/{org[0]}/convert', dict(version=org[1])), [200, 409, 409, 409])
        self.assertEqual(self.rows('SELECT count(*) FROM organization_conversions'), [(1,)])

    def test_simultaneous_intake_creates_one_lead(self):
        codes = sorted(r[0] for r in race(4, lambda i: self.s.call('POST', '/api/requests', FORM)))
        self.assertEqual(codes, [201] * 4)
        self.assertEqual(self.rows('SELECT count(*) FROM requests'), [(4,)])
        self.assertEqual(self.rows('SELECT count(*) FROM opportunities'), [(1,)])
        self.assertEqual(self.rows('SELECT outcome,count(*) FROM request_leads GROUP BY 1 ORDER BY 1'), [('CREATED', 1), ('DUPLICATE', 3)])


class SessionTests(Base):
    password = 'Synthetic-password-123!'

    def enrol(self, name='named.admin', role='ADMIN'):
        key = self.s.ok('POST', '/api/admin/accounts', dict(username=name, role=role, consultant_id=''), status=201)
        self.auth('activate', dict(username=name, password=self.password, key=key['key']))
        return key['id']

    def auth(self, action, payload, session=None, status=200):
        # Bypass the limiter only; it has its own test.
        authentication.ATTEMPTS.clear()
        connection = routes.HTTPConnection('127.0.0.1', self.s.port, timeout=30)
        try:
            head = {'Content-Type': 'application/json', 'Origin': self.s.origin, 'X-DSIG-Session': 'cookie'}
            if session:
                head.update({'Authorization': 'Bearer session', 'Cookie': 'dsig_session=' + session})
            connection.request('POST', '/api/auth/' + action, json.dumps(payload), head)
            response = connection.getresponse()
            body = json.loads(response.read())
            self.assertEqual(response.status, status, (action, body))
            cookie = response.headers.get('Set-Cookie', '')
            return body, cookie.split(';')[0].partition('=')[2]
        finally:
            connection.close()

    def login(self, name='named.admin', status=200, **extra):
        return self.auth('login', dict(username=name, password=self.password, **extra), status=status)[1]

    def mfa(self):
        ident = self.enrol()
        first = self.login()
        self.assertEqual(self.s.call('GET', '/api/admin/accounts', session=first)[0], 403)
        secret = self.auth('mfa-setup', {'password': self.password}, first)[0]['secret']
        codes = self.auth('mfa-confirm', {'code': authentication.totp(secret, int(time.time()) // 30)}, first)[0]['recovery_codes']
        self.assertEqual(self.s.call('GET', '/api/admin/accounts', session=first)[0], 401)
        with self.s.db() as db, db:
            db.execute('UPDATE mfa SET last_step=-1')
        return ident, secret, codes

    def test_mfa_code_usable_once_concurrently(self):
        ident, secret, codes = self.mfa()
        self.login(status=401)
        self.login(status=401, otp='000000' if authentication.verify_code(secret, '000000', -1) is None else '999999')
        for otp in (authentication.totp(secret, int(time.time()) // 30), codes[0]):
            authentication.ATTEMPTS.clear()
            body = dict(username='named.admin', password=self.password, otp=otp)
            results = race(3, lambda i: self.s.call('POST', '/api/auth/login', body)[0])
            self.assertEqual(sorted(results), [200, 401, 401])
        refused = self.rows("SELECT count(*) FROM access_events WHERE actor='named.admin' AND action='MFA_REFUSEE'")
        self.assertEqual(refused, [(6,)])

    def test_expiry_disable_rotate_and_logout_revoke(self):
        ident = self.enrol('named.rh', 'RH')
        allowed = lambda token: self.s.call('GET', '/api/admin/consultants', session=token)[0]
        a, b = self.login('named.rh'), self.login('named.rh')
        self.assertEqual((allowed(a), allowed(b)), (200, 200))
        self.auth('logout', {}, a)
        self.assertEqual((allowed(a), allowed(b)), (401, 200))
        with self.s.db() as db, db:
            db.execute('UPDATE sessions SET expires=?', (int(time.time()),))
        self.assertEqual(allowed(b), 401)
        c, d = self.login('named.rh'), self.login('named.rh')
        self.auth('revoke-others', {'password': self.password}, d)
        self.assertEqual((allowed(c), allowed(d)), (401, 200))
        self.s.ok('PATCH', '/api/admin/accounts/' + ident, {'action': 'ROTATE'})
        self.assertEqual(allowed(d), 401)
        self.login('named.rh', status=401)

    def test_role_change_is_effective_immediately(self):
        token = self.s.session('COMMERCIAL')
        self.assertEqual(self.s.call('GET', '/api/admin/crm', session=token)[0], 200)
        with self.s.db() as db, db:
            db.execute("UPDATE accounts SET role='RH' WHERE id='COMMERCIAL'")
        self.assertEqual(self.s.call('GET', '/api/admin/crm', session=token)[0], 403)
        self.s.ok('PATCH', '/api/admin/accounts/COMMERCIAL'.replace('COMMERCIAL', routes.ZERO), {'action': 'DISABLE'}, status=404)
        with self.s.db() as db, db:
            db.execute("UPDATE accounts SET enabled=0")
        self.assertEqual(self.s.call('GET', '/api/admin/consultants', session=token)[0], 401)

    def test_activation_race_and_login_limit(self):
        key = self.s.ok('POST', '/api/admin/accounts', dict(username='named.rh', role='RH', consultant_id=''), status=201)['key']
        results = race(3, lambda i: self.s.call('POST', '/api/auth/activate', dict(
            username='named.rh', password=f'Synthetic-password-{i}!', key=key))[0])
        self.assertEqual(sorted(results), [200, 401, 401])
        authentication.ATTEMPTS.clear()
        codes = [self.s.call('POST', '/api/auth/login', dict(username='named.rh', password='x' * 13))[0] for _ in range(11)]
        self.assertEqual(codes, [401] * 10 + [429])


class RobustnessTests(Base):
    """A hostile body must get an explicit refusal, never a dropped connection, and must not write."""

    def refused(self, path, body, method='POST', admin=True, raw=None):
        before = self.s.fingerprint()
        code, answer = self.s.call(method, path, body, admin=admin, raw=raw)
        self.assertEqual(code, 400, answer)
        self.assertIn('error', json.loads(answer))
        self.assertEqual(self.s.fingerprint(), before)

    def test_lone_surrogates(self):
        for key in ('nom', 'org', 'message'):
            server.RATE.clear()
            self.refused('/api/requests', FORM | {key: 'x\ud800'}, admin=False)
        self.refused('/api/admin/crm/organizations', dict(name='x\udfff', kind='CLIENT', country='', notes=''))
        self.refused('/api/admin/consultants', dict(name='x\ud800', email='a@example.invalid', role='R', skills='S', location='',
                     experience='', availability='', notes='', status='DISPONIBLE'))
        self.refused('/api/admin/tenders', dict(title='x\ud800', client='c', reference='', deadline='2030-01-01', owner='', notes='',
                     currency='EUR', budget='', stage='VEILLE'))
        o = self.s.chain('rr')
        self.refused('/api/admin/billing/payments', dict(invoice_id=o['invoice'], reference='\ud800', amount='1', paid_date='2020-02-01'))

    def test_oversized_integers_and_dates(self):
        o = self.s.chain('rr')
        meeting = dict(opportunity_id=o['opportunity'], title='T', starts='2030-01-01T10:00:00+00:00', ends='2030-01-01T11:00:00+00:00')
        rdv = self.s.ok('POST', '/api/admin/crm/appointments', meeting, status=201)['id']
        self.refused('/api/admin/crm/appointments/' + rdv, dict(status='ANNULE', version=10**30), 'PATCH')
        self.refused('/api/admin/crm/appointments', meeting | {'starts': '0001-01-01T00:00:00+23:00'})
        task = self.s.ok('POST', '/api/admin/crm/tasks', dict(title='T', kind='APPEL', due_date='2030-01-01', opportunity_id='', owner_id=''), status=201)['id']
        self.refused('/api/admin/crm/tasks/' + task, dict(status='FAIT', version=10**30), 'PATCH')
        t = self.s.ok('GET', '/api/admin/crm/email-templates')['items'][0]
        self.refused('/api/admin/crm/email-templates/' + t['id'], dict(name='N', subject='S', body='B', language='fr', active=True, version=10**30), 'PATCH')

    def test_deeply_nested_json(self):
        self.refused('/api/requests', None, admin=False, raw=b'[' * 15900)
        self.refused('/api/admin/tenders', None, raw=b'[' * 31900)
        self.refused('/api/admin/documents', None, raw=b'[' * 1000000)

    def test_locked_database_is_reported(self):
        token = self.s.admin_token
        real = server.connect

        def short(path=None):
            db = real(path)
            db.execute('PRAGMA busy_timeout=50')
            return db
        with self.s.db() as lock, patch.object(server, 'connect', short):
            lock.execute('BEGIN EXCLUSIVE')
            lock.execute("INSERT INTO access_events(actor,action,resource) VALUES('x','x','x')")
            with patch.object(server, 'connect', lambda path=None: (_ for _ in ()).throw(server.sqlite3.OperationalError('database is locked'))):
                code, body = self.s.call('GET', '/api/admin/crm', headers={'Authorization': 'Bearer ' + token})
            lock.rollback()
        self.assertEqual(code, 503)
        self.assertNotIn(b'locked', body)


class PublicFormTests(Base):
    def test_abuse_controls(self):
        for change in ({'consent': False}, {'consent': 'true'}, {'website': 'http://spam.invalid'}, {'extra': 'x'}, {'email': 'x'},
                       {'email': 'a@b.c\r\nBcc: x@y.z'}, {'nom': ''}, {'nom': 'x' * 121}, {'message': 'x' * 4001}, {'nom': 'a\x00'},
                       {'besoin': 'ADMIN'}, {'status': 'GAGNEE'}, {'id': 'x'}, {'language': 'de'}, {'telephone': 'javascript:'}, {'nom': ['x']}):
            with self.subTest(change=change):
                server.RATE.clear()
                self.assertEqual(self.s.call('POST', '/api/requests', FORM | change)[0], 400)
        for headers, code in (({'Origin': 'https://evil.invalid'}, 403), ({'Sec-Fetch-Site': 'cross-site'}, 403), ({'Content-Type': 'text/plain'}, 415)):
            self.assertEqual(self.s.call('POST', '/api/requests', FORM, headers=headers)[0], code)
        self.assertEqual(self.s.call('POST', '/api/requests', None, raw=b'{"a":"' + b'x' * 17000 + b'"}')[0], 413)
        self.assertEqual(self.rows('SELECT count(*) FROM requests'), [(0,)])
        self.assertEqual(self.rows('SELECT count(*) FROM contact_mail'), [(0,)])

    def test_rate_limit_holds_under_concurrency(self):
        codes = sorted(r[0] for r in race(8, lambda i: self.s.call('POST', '/api/requests', FORM)))
        self.assertEqual(codes, [201] * 5 + [429] * 3)
        self.assertEqual(self.rows('SELECT count(*) FROM requests'), [(5,)])

    def test_content_is_stored_verbatim_and_not_executed(self):
        hostile = "<script>alert(1)</script>' ; DROP TABLE requests;--"
        self.s.ok('POST', '/api/requests', FORM | {'nom': hostile, 'org': '=HYPERLINK("x")'}, status=201)
        item = self.s.ok('GET', '/api/admin/requests')['items'][0]
        self.assertEqual((item['nom'], item['org']), (hostile, '=HYPERLINK("x")'))
        for path in ('/api/requests', '/api/requests/' + item['id']):
            self.assertEqual(self.s.call('GET', path)[0], 404)


class PersistenceTests(Base):
    def test_state_survives_process_restart(self):
        env = dict(PATH=os.environ['PATH'], HOME=str(self.s.path.parent), DSIG_ENV='REC', DSIG_CONTAINER='0',
                   DSIG_DB=str(self.s.path.parent / 'restart.sqlite3'), DSIG_ADMIN_TOKEN=self.s.admin_token,
                   DSIG_DOCUMENT_KEY=Fernet.generate_key().decode(), DSIG_MFA_KEY=Fernet.generate_key().decode(), PYTHONDONTWRITEBYTECODE='1')
        code = ("import server,json\nwith server.connect(): pass\n"
                "server.antivirus=None\nimport antivirus;antivirus.scan=lambda d:None\n"
                "h=server.BoundedHTTPServer(('127.0.0.1',0),server.Handler)\nprint(json.dumps(h.server_address[1]),flush=True)\nh.serve_forever()")
        views = ('requests', 'crm', 'crm/organizations', 'quotes', 'missions', 'consultants', 'documents', 'billing', 'billing/receivables',
                 'billing/contracts', 'crm/customer-success')

        def session(work):
            child = subprocess.Popen([sys.executable, '-c', code], cwd=Path(server.__file__).parent, env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                with patch.object(self.s, 'port', json.loads(child.stdout.readline())):
                    with patch.object(self.s, 'origin', f'http://127.0.0.1:{self.s.port}'):
                        return work()
            finally:
                child.kill()  # abrupt stop: only committed data may be relied upon
                child.wait()
                child.stdout.close()

        def write():
            o = self.s.chain('pp')
            self.s.ok('POST', '/api/requests', FORM, status=201)
            self.s.ok('POST', '/api/admin/billing/payments', dict(invoice_id=o['invoice'], reference='P', amount='150', paid_date='2020-02-01'), status=201)
            return o, {v: self.s.ok('GET', '/api/admin/' + v) for v in views}, self.s.call('GET', '/api/admin/documents/' + o['document'], admin=True)

        o, before, document = session(write)
        self.assertEqual(document[0], 200)
        after, again = session(lambda: ({v: self.s.ok('GET', '/api/admin/' + v) for v in views},
                                        self.s.call('GET', '/api/admin/documents/' + o['document'], admin=True)))
        self.assertEqual(after, before)
        self.assertEqual(again, document)


if __name__ == '__main__':
    unittest.main()
