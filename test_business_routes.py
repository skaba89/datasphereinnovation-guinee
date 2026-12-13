"""Every route of server.py, against every role, over real HTTP and a real SQLite file.

The route list is read from the routing source; AUTHORISATION is written independently of
accounts.ROLES. A route that is routed but not declared (or the reverse) fails.
"""
import ast
import hashlib
import json
import os
import secrets
import tempfile
import textwrap
import threading
import time
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import accounts
import antivirus
import authentication
import server

try:
    from re import _parser as sre
except ImportError:
    import sre_parse as sre

ZERO = '00000000-0000-4000-8000-000000000000'
LETTERS = dict(A='ADMIN', D='DIRECTION', C='COMMERCIAL', R='RH', P='PROJET', K='CONTROLE',
               F='COMPTABLE', U='AUDITEUR', N='CONSULTANT', L='CLIENT')
MFA = {'ADMIN', 'CLIENT', 'DIRECTION', 'CONTROLE', 'COMPTABLE', 'AUDITEUR'}
PUBLIC = {'GET /api/health', 'GET /api/ready', 'POST /api/requests', 'GET /api/auth/me',
          *('POST /api/auth/' + x for x in ('activate', 'login', 'logout', 'mfa-setup', 'mfa-confirm',
                                            'revoke-others', 'change-password'))}
AUTHORISATION = {}
for line in textwrap.dedent('''
    GET ADC crm crm/appointments crm/tasks crm/email-templates crm/emails crm/search crm/organizations
    GET ADC crm/organizations/ID/overview crm/catalogue crm/saas-offers crm/saas-subscriptions crm/saas-subscriptions/ID/billing
    GET ADC crm/saas-commercial crm/saas-renewals crm/customer-success crm/customer-success/ID crm/customer-growth crm/partners
    GET ADC crm/acquisition
    GET ACR requests
    GET ADCPK quotes quotes/ID/pdf
    GET ADC tenders tenders/ID/requirements
    GET ADC crm/price-grid
    POST AC crm/price-grid
    POST A crm/price-grid/ID/decision
    GET ACRP consultants
    GET AR recruitment
    GET ADPKF missions missions/eligible missions/ID/activity missions/ID/renewals
    GET ADKF billing billing/milestones billing/contracts billing/schedule billing/receivables billing/forecast
    GET ADKF billing/planned-expenses billing/saas-receivables billing/saas-profitability billing/saas-monthly
    GET ADKF billing/payment-corrections billing/reconciliation billing/expenses billing/partner-commissions billing/partner-targets billing/partner-costs
    GET ADKF billing/kora-batches billing/mobile-payments
    GET AF billing/kora-batches/ID/file
    GET ADKU direction direction/reporting direction/weekly-report direction/financial-consolidation direction/reconciliation
    GET ADKU direction/saas-monthly direction/saas-commercial direction/saas-renewals direction/customer-success
    GET ADKU direction/customer-growth direction/partners direction/partner-commissions direction/partner-profitability direction/partner-targets
    GET A accounts documents documents/ID documents/ID/publication
    GET AU audit
    GET AC requests/ID/triage
    POST AC requests/ID/triage
    GET AD alerts
    GET ADCPF notifications
    GET N my-activity
    GET L client-portal client-portal/documents/ID client-portal/tickets/ID
    POST AC crm crm/appointments crm/tasks crm/emails crm/emails/preview crm/organizations crm/organizations/ID/convert
    POST AC crm/saas-simulation crm/saas-offers crm/saas-offers/ID/decision crm/saas-subscriptions/ID/renewal-contact
    POST AC crm/customer-success/ID/messages crm/customer-success/ID/notes crm/customer-success/ID/reopen
    POST AC crm/customer-success crm/customer-success/ID/resolve crm/customer-growth crm/customer-growth/survey crm/customer-growth/ID/close crm/partners
    GET A crm/saas-subscriptions/ID/change
    POST A crm/saas-subscriptions/ID/change
    POST A crm/email-templates crm/saas-subscriptions crm/saas-subscriptions/ID/billing crm/saas-subscriptions/ID/decision
    POST AC requests/ID/convert quotes quotes/ID/contract quotes/ID/transmission tenders
    POST AC tenders/ID/requirements tenders/ID/requirements/extract
    POST A requests/ID/erase accounts documents documents/ID/publication
    POST AR consultants recruitment
    POST AP missions missions/ID/activity missions/ID/team missions/ID/renewals
    POST AF billing/milestones billing/invoices billing/payments billing/credit-notes billing/schedule billing/reminders billing/planned-expenses
    POST AF billing/saas-profitability billing/saas-budget billing/reconciliation billing/expenses
    POST AF billing/payment-corrections
    POST AF billing/saas-receivables/1/receipt billing/saas-receivables/1/reminder
    POST AF billing/kora-batches billing/kora-batches/ID/decision billing/kora-batches/ID/receipt
    POST AF billing/mobile-payments billing/mobile-payments/ID/decision
    POST AF billing/partner-commissions billing/partner-targets billing/partner-costs
    POST ADCPF notifications
    POST N my-activity
    POST L client-portal client-portal/tickets/ID/messages client-portal/tickets/ID/reopen client-portal/tickets/ID/rating
    PATCH AC requests/ID requests/ID/triage requests/ID/workflow crm/ID crm/appointments/ID crm/tasks/ID crm/organizations/ID quotes/ID tenders/ID tenders/requirements/ID
    PATCH AC crm/customer-success/ID
    PATCH A crm/email-templates/ID accounts/ID
    PATCH AR consultants/ID
    PATCH AP missions/ID missions/activity/ID missions/ID/renewals/ID
    PATCH AF billing/milestones/ID billing/schedule/ID billing/planned-expenses/ID
    ''').strip().splitlines():
    method, letters, *paths = line.split()
    for path in paths:
        key = f'{method} /api/admin/{path}'
        if key in AUTHORISATION:
            raise ValueError('duplicate declaration ' + key)
        AUTHORISATION[key] = {LETTERS[x] for x in letters}


def expand(pattern):
    """All concrete paths of a routing expression (identifiers become ID or 1)."""
    def walk(nodes):
        results = ['']
        for op, arg in nodes:
            name = str(op)
            if name == 'LITERAL':
                options = [chr(arg)]
            elif name == 'SUBPATTERN':
                options = walk(arg[-1])
            elif name == 'BRANCH':
                options = [x for branch in arg[1] for x in walk(branch)]
            elif name == 'MAX_REPEAT' and arg[:2] == (0, 1):
                options = [''] + walk(arg[2])
            elif name == 'MAX_REPEAT' and [str(x[0]) for x in arg[2]] == ['IN'] and arg[0] == arg[1] == 36:
                options = ['ID']
            elif name == 'MAX_REPEAT' and [str(x[0]) for x in arg[2]] == ['IN'] and arg[0] == 1:
                options = ['1']
            else:
                raise ValueError('unsupported routing expression ' + pattern)
            results = [a + b for a in results for b in options]
        return results
    return walk(sre.parse(pattern))


def routed(source):
    """(method, path) pairs named by the do_* methods of a server source."""
    found = set()
    handler = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == 'Handler')
    for function in handler.body:
        if isinstance(function, ast.FunctionDef) and function.name.startswith('do_'):
            for node in ast.walk(function):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and 'api/' in node.value:
                    if not node.value.startswith('/api/'):
                        raise ValueError('unsupported routing literal')
                    for path in expand(node.value):
                        found.add(function.name[3:] + ' ' + path)
    return found


def handler_methods(source):
    handler = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == 'Handler')
    return {n.name for n in handler.body if isinstance(n, ast.FunctionDef) and n.name.startswith('do_')}


class JoinedHTTPServer(server.ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True


class BusinessServer:
    """Real HTTP server over a private SQLite file, with one nominative session per role."""

    def __init__(self, test):
        tmp = tempfile.TemporaryDirectory()
        test.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'business.sqlite3'
        self.admin_token = secrets.token_urlsafe(48)
        for change in (patch.dict(os.environ, dict(DSIG_ENV='REC', DSIG_HTTPS_ORIGIN='', DSIG_MFA_KEY=Fernet.generate_key().decode(),
                                                   DSIG_DOCUMENT_KEY=Fernet.generate_key().decode(),
                                                   DSIG_MFA_REQUIRED_ROLES='DIRECTION,CONTROLE,COMPTABLE,AUDITEUR')),
                       patch.object(server, 'DB', self.path), patch.object(server, 'ADMIN_TOKEN', self.admin_token),
                       patch.object(server.Handler, 'log_message', lambda *a: None),
                       patch.object(antivirus, 'scan', lambda data: None)):
            change.start()
            test.addCleanup(change.stop)
        server.RATE.clear()
        authentication.ATTEMPTS.clear()
        test.addCleanup(server.RATE.clear)
        test.addCleanup(authentication.ATTEMPTS.clear)
        self.http = JoinedHTTPServer(('127.0.0.1', 0), server.Handler)
        self.port = self.http.server_address[1]
        thread = threading.Thread(target=self.http.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        thread.start()

        def stop():
            self.http.shutdown()
            self.http.server_close()
            thread.join()
        test.addCleanup(stop)
        self.origin = f'http://127.0.0.1:{self.port}'
        self.sessions = {}

    def db(self):
        return closing(server.connect(self.path))

    def session(self, role, name=None, *, mfa=None, consultant='', organization=''):
        name = name or role
        token = 'dsig_' + secrets.token_urlsafe(32)
        with self.db() as db, db:
            db.execute('INSERT INTO accounts(id,username,role,key_hash,consultant_id) VALUES(?,?,?,?,?)',
                       (name, name, role, accounts.digest(secrets.token_urlsafe(32)), consultant))
            db.execute('INSERT INTO credentials VALUES(?,?,?)', (name, '00' * 16, 'synthetic'))
            db.execute('INSERT INTO sessions VALUES(?,?,?)', (accounts.digest(token), name, int(time.time()) + 1800))
            if role in MFA if mfa is None else mfa:
                db.execute('INSERT INTO mfa(account_id,secret,enabled) VALUES(?,?,1)', (name, 'synthetic'))
            if organization:
                db.execute('INSERT INTO client_accounts VALUES(?,?)', (name, organization))
        self.sessions[name] = token
        return token

    def call(self, method, path, payload=None, session=None, *, admin=False, headers=None, raw=None):
        head = {}
        body = raw if raw is not None else None if payload is None else json.dumps(payload).encode()
        if method != 'GET':
            head['Origin'] = self.origin
            head['Content-Type'] = 'application/json'
        if session:
            head.update({'Authorization': 'Bearer session', 'Cookie': 'dsig_session=' + session})
        if admin:
            head['Authorization'] = 'Bearer ' + self.admin_token
        head.update(headers or {})
        connection = HTTPConnection('127.0.0.1', self.port, timeout=30)
        try:
            connection.request(method, path, body, {k: v for k, v in head.items() if v is not None})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def ok(self, method, path, payload=None, session=None, status=200, **extra):
        code, body = self.call(method, path, payload, session, admin=not session, **extra)
        if code != status:
            raise AssertionError((method, path, code, body[:300]))
        return json.loads(body)

    def fingerprint(self):
        with self.db() as db:
            tables = sorted(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name<>'access_events'"))
            # Empty tables are omitted: some modules create theirs on first use.
            content = {t: sorted(db.execute(f'SELECT * FROM "{t}"').fetchall()) for t in tables}
            return {t: hashlib.sha256(repr(rows).encode()).hexdigest() for t, rows in content.items() if rows}

    def chain(self, tag):
        """Organisation, opportunity, accepted quote, contract, mission, invoice and document through the API."""
        o = {}
        o['organization'] = self.ok('POST', '/api/admin/crm/organizations', dict(name='Org ' + tag, kind='CLIENT', country='', notes=''), status=201)['id']
        o['opportunity'] = self.ok('POST', '/api/admin/crm', dict(
            company='Org ' + tag, contact='', email=f'{tag}@example.invalid', title='Opp ' + tag, mode='REGIE', skills='', consultant_id='',
            next_action='', followup='', notes='', status='GAGNE', organization_id=o['organization']), status=201)['id']
        o['consultant'] = self.ok('POST', '/api/admin/consultants', dict(
            name='Consultant ' + tag, email=tag + '@example.invalid', role='Data', skills='SQL', location='', experience='',
            availability='', notes='', status='DISPONIBLE'), status=201)['id']
        o['quote'] = self.ok('POST', '/api/admin/quotes', dict(
            opportunity_id=o['opportunity'], title='Quote ' + tag, scope='S', mode='REGIE', currency='EUR', days='10', rate='500',
            daily_cost='300', expenses='0', fixed_price='0', status='PROPOSE', valid_until='2099-12-31', terms='T'), status=201)['id']
        path = '/api/admin/quotes/' + o['quote']
        for action in ('TRANSMIS', 'ACCEPTE'):
            self.ok('POST', path + '/transmission', dict(version=1, action=action, evidence='E'))
        self.ok('POST', path + '/contract', dict(version=2, reference='C-' + tag, signed_date='2020-01-01', evidence='E'), status=201)
        o['mission'] = self.ok('POST', '/api/admin/missions', dict(quote_id=o['quote'], consultant_id=o['consultant'],
                               contract_ref='C-' + tag, start_date='2020-01-01', end_date='2020-12-31'), status=201)['id']
        o['activity'] = self.ok('POST', f"/api/admin/missions/{o['mission']}/activity", dict(
            work_date='2020-01-02', worked='1', billable='1', expenses='0', description='D'), status=201)['id']
        self.ok('PATCH', '/api/admin/missions/activity/' + o['activity'], {'status': 'VALIDE'})
        o['invoice'] = self.ok('POST', '/api/admin/billing/invoices', dict(
            mission_id=o['mission'], reference='I-' + tag, amount='400', due_date='2020-02-01'), status=201)['id']
        import base64
        pdf = f'%PDF-1.4\n{tag}\n%%EOF'.encode()
        o['document'] = self.ok('POST', '/api/admin/documents', dict(
            category='CONTRAT', entity_id=o['mission'], title='Doc ' + tag, content=base64.b64encode(pdf).decode()), status=201)['id']
        o['ticket'] = self.ok('POST', '/api/admin/crm/customer-success', dict(
            organization_id=o['organization'], title='Ticket ' + tag, priority='NORMALE', due_on='2099-01-01'), status=201)['id']
        return o


class RouteMatrixTests(unittest.TestCase):
    def test_every_route_is_declared(self):
        source = Path(server.__file__).read_text(encoding='utf-8')
        self.assertEqual(routed(source), set(AUTHORISATION) | PUBLIC)
        self.assertEqual(handler_methods(source), {'do_GET', 'do_POST', 'do_PATCH'})
        self.assertEqual(set(LETTERS.values()), set(accounts.ROLES))

    def test_undeclared_route_is_detected(self):
        source = Path(server.__file__).read_text(encoding='utf-8')
        declared = set(AUTHORISATION) | PUBLIC
        anchor = "        if self.path=='/api/admin/documents':"
        for line in ("if self.path=='/api/admin/new':pass", "if re.fullmatch(r'/api/admin/new/[0-9a-f-]{36}',self.path):pass",
                     "if self.path.startswith('/api/admin/new'):pass", "if self.path in ('/api/admin/new','/x'):pass"):
            with self.subTest(line=line):
                mutated = source.replace(anchor, '        ' + line + '\n' + anchor, 1)
                self.assertNotEqual(mutated, source)
                self.assertEqual({x.split('/')[3] for x in routed(mutated) - declared}, {'new'})

    def test_rbac_matrix_over_http(self):
        s = BusinessServer(self)
        o = s.chain('x')
        for role in LETTERS.values():
            s.session(role, consultant=o['consultant'] if role == 'CONSULTANT' else '',
                      organization=o['organization'] if role == 'CLIENT' else '')
        for role in MFA:
            s.session(role, 'nomfa-' + role, mfa=False)
        before, accepted, denied = s.fingerprint(), 0, 0
        for route, allowed in AUTHORISATION.items():
            method, path = route.split()
            path = path.replace('ID', ZERO)
            payload = None if method == 'GET' else {}
            for name, token in s.sessions.items():
                with self.subTest(route=route, actor=name):
                    code, _ = s.call(method, path, payload, token)
                    if name in allowed:
                        accepted += 1
                        self.assertNotIn(code, (401, 403, 500, 501))
                    else:
                        denied += 1
                        self.assertEqual(code, 403)
            for headers in ({}, {'Authorization': 'Bearer session', 'Cookie': 'dsig_session=dsig_' + 'a' * 43},
                            {'Authorization': 'Bearer dsig_' + 'b' * 43}, {'Authorization': 'Basic eDp5'}):
                with self.subTest(route=route, headers=headers):
                    self.assertEqual(s.call(method, path, payload, headers=headers)[0], 401)
        self.assertEqual(accepted + denied, len(AUTHORISATION) * 16)
        self.assertEqual(s.fingerprint(), before)

    def test_csrf_on_every_mutating_route(self):
        s = BusinessServer(self)
        for role in LETTERS.values():
            s.session(role)
        before = s.fingerprint()
        for route, allowed in AUTHORISATION.items():
            method, path = route.split()
            role = sorted(allowed)[0]
            cases = ({'Sec-Fetch-Site': 'cross-site'}, {'Origin': 'https://evil.invalid'}) + (() if method == 'GET' else ({'Origin': None}, {'Origin': 'null'}))
            for headers in cases:
                with self.subTest(route=route, headers=headers):
                    self.assertEqual(s.call(method, path.replace('ID', ZERO), None if method == 'GET' else {}, s.sessions[role], headers=headers)[0], 403)
        self.assertEqual(s.fingerprint(), before)

    def test_body_controls_on_every_mutating_route(self):
        s = BusinessServer(self)
        for role in LETTERS.values():
            s.session(role)
        before = s.fingerprint()
        bodyless = {'POST /api/admin/requests/ID/convert', 'POST /api/admin/requests/ID/erase'}
        for route, allowed in AUTHORISATION.items():
            method, path = route.split()
            if method == 'GET':
                continue
            token, path = s.sessions[sorted(allowed)[0]], path.replace('ID', ZERO)
            expected = (404,) if route in bodyless else (400, 403, 404, 409)
            for raw, headers in ((b'', {}), (b'[]', {}), (b'null', {}), (b'"x"', {}), (b'{', {}), (b'\xff\xfe', {}),
                                 (b'{}', {'Content-Type': 'text/plain'}), (b'{"a":"\\ud800"}', {}), (b'{"version":' + b'9' * 60 + b'}', {})):
                with self.subTest(route=route, raw=raw[:30], headers=headers):
                    self.assertIn(s.call(method, path, None, token, raw=raw, headers=headers)[0], expected)
        self.assertEqual(s.fingerprint(), before)

    def test_unknown_methods_and_paths(self):
        s = BusinessServer(self)
        admin = s.session('ADMIN')
        for method in ('PUT', 'DELETE', 'OPTIONS', 'TRACE'):
            self.assertEqual(s.call(method, '/api/admin/accounts', {}, admin)[0], 501)
        for method in ('POST', 'PATCH'):
            for path in ('/api/admin/unknown', '/api/admin/crm/../accounts', '/api/admin/accounts/', '/api/admin/accounts?x=1'):
                self.assertEqual(s.call(method, path, {}, admin)[0], 404, (method, path))


class TenantIsolationTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.a, self.b = self.s.chain('aa'), self.s.chain('bb')
        for tag, o in (('a', self.a), ('b', self.b)):
            self.s.session('CLIENT', 'client-' + tag, organization=o['organization'])
            self.s.session('CONSULTANT', 'consultant-' + tag, consultant=o['consultant'])

    def get(self, actor, path, status=200):
        return self.s.ok('GET', '/api/admin/' + path, session=self.s.sessions[actor], status=status)

    def test_real_identifiers_never_open_a_staff_route(self):
        before = self.s.fingerprint()
        for route in AUTHORISATION:
            if 'ID' not in route:
                continue
            method, path = route.split()
            for other, o in (('a', self.b), ('b', self.a)):
                for kind, ident in o.items():
                    for actor in ('client-', 'consultant-'):
                        code, body = self.s.call(method, path.replace('ID', ident), None if method == 'GET' else {}, self.s.sessions[actor + other])
                        # The portal route is the client's own: an unpublished document does not exist there.
                        portal = actor == 'client-' and '/client-portal/' in path
                        self.assertEqual(code, 404 if portal else 403, (route, kind))
                        self.assertNotIn(b'%PDF', body)
        self.assertEqual(self.s.fingerprint(), before)

    def test_portal_projections_are_disjoint(self):
        for tag, own, foreign in (('a', 'aa', 'bb'), ('b', 'bb', 'aa')):
            for kind, ref in (('contracts', 'C-'), ('invoices', 'I-')):
                data = self.get('client-' + tag, 'client-portal?kind=' + kind)
                self.assertEqual([r['reference'] for r in data['items']], [ref + own])
                self.assertEqual(self.get('client-' + tag, f'client-portal?kind={kind}&q={ref}{foreign}')['total'], 0)
                for internal in ('daily_cost', 'rate', 'actor', 'mission_id', 'id'):
                    self.assertNotIn(internal, data['items'][0])
            # Staff tickets opened internally are not published to the portal.
            self.assertEqual(self.get('client-' + tag, 'client-portal?kind=tickets')['total'], 0)
        for query in ('organization_id=', 'account_id=', 'kind=contracts&kind=tickets', 'kind=quotes'):
            self.get('client-a', 'client-portal?' + query + self.b['organization'], status=400)

    def test_portal_lists_its_own_accounts_only(self):
        # V333: invited, suspended and archived colleagues; the other organisation never appears.
        for name in ('invite', 'suspendu', 'archive'):
            self.s.session('CLIENT', name, organization=self.a['organization'])
        with self.s.db() as db, db:
            db.execute("DELETE FROM credentials WHERE account_id='invite'")
            db.execute("UPDATE accounts SET enabled=0 WHERE id IN ('suspendu','archive')")
            db.execute("INSERT INTO archived_accounts(account_id) VALUES('archive')")
        self.assertEqual(self.get('client-a', 'client-portal?kind=access')['items'],
                         [{'name': 'client-a', 'state': 'ACTIF'}, {'name': 'invite', 'state': 'A_ACTIVER'}, {'name': 'suspendu', 'state': 'SUSPENDU'}])
        self.assertEqual([x['name'] for x in self.get('client-b', 'client-portal?kind=access')['items']], ['client-b'])
        path, token = '/api/admin/client-portal', self.s.sessions['client-a']
        self.s.ok('POST', path, dict(title='T', description='D', category='SECRET'), token, 400)
        self.s.ok('POST', path, dict(title='T', description='D', category=3), token, 400)
        ident = self.s.ok('POST', path, dict(title='Ajouter une personne', description='D', category='ACCES'), token, 201)['id']
        self.assertEqual(self.s.ok('GET', '/api/admin/crm/customer-success/' + ident)['ticket']['category'], 'ACCES')
        with self.s.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM client_accounts WHERE organization_id=?', (self.a['organization'],)).fetchone()[0], 4)

    def test_portal_tickets_and_rebinding(self):
        path, token = '/api/admin/client-portal', self.s.sessions['client-a']
        self.s.ok('POST', path, dict(title='T', description='D', organization_id=self.b['organization']), token, 400)
        ident = self.s.ok('POST', path, dict(title='T', description='D'), token, 201)['id']
        self.assertEqual([t['id'] for t in self.get('client-a', 'client-portal?kind=tickets')['items']], [ident])
        self.assertEqual(self.get('client-b', 'client-portal?kind=tickets')['total'], 0)
        with self.s.db() as db, db:
            db.execute("DELETE FROM client_accounts WHERE account_id='client-a'")
        self.get('client-a', 'client-portal', status=403)

    def test_organisation_downgrade_closes_the_portal(self):
        self.s.ok('PATCH', '/api/admin/crm/organizations/' + self.a['organization'],
                  dict(name='Org aa', kind='PARTENAIRE', country='', notes='', version=1))
        self.get('client-a', 'client-portal', status=403)

    def test_consultant_scope(self):
        data = self.get('consultant-a', 'my-activity')
        self.assertEqual([m['id'] for m in data['missions']], [self.a['mission']])
        self.assertEqual({e['mission_id'] for e in data['items']}, {self.a['mission']})
        self.assertFalse({'rate', 'daily_cost', 'fixed_price'} & set(data['missions'][0]))
        entry = dict(mission_id=self.b['mission'], work_date='2020-01-03', worked='1', billable='1', expenses='0', description='D')
        self.s.ok('POST', '/api/admin/my-activity', entry, self.s.sessions['consultant-a'], 403)
        self.s.ok('POST', '/api/admin/my-activity', entry | {'mission_id': self.a['mission'], 'consultant_id': self.b['consultant']},
                  self.s.sessions['consultant-a'], 400)

    def test_commercial_task_ownership_and_personal_reads(self):
        one, two = self.s.session('COMMERCIAL', 'one'), self.s.session('COMMERCIAL', 'two')
        task = self.s.ok('POST', '/api/admin/crm/tasks', dict(title='T', kind='APPEL', due_date='2020-01-01', opportunity_id='', owner_id='me'), one, 201)['id']
        path = '/api/admin/crm/tasks/' + task
        self.s.ok('PATCH', path, dict(status='FAIT', version=1), two, 403)
        self.s.ok('PATCH', path, dict(due_date='2030-01-01', version=1), two, 403)
        self.assertEqual(self.get('two', 'crm/tasks')['items'], [])
        self.s.ok('PATCH', path, dict(status='FAIT', version=1), one)

    def test_cross_mission_renewal_and_document_links(self):
        base = '/api/admin/missions/'
        project = self.s.session('PROJET')
        rid = self.s.ok('POST', base + self.a['mission'] + '/renewals', dict(new_end='2021-12-31', reference='R', reason='R'), project, 201)['id']
        admin = self.s.session('ADMIN')
        self.s.ok('PATCH', base + self.b['mission'] + '/renewals/' + rid, {'status': 'VALIDE'}, admin, 409)
        self.s.ok('PATCH', base + self.a['mission'] + '/renewals/' + rid, {'status': 'VALIDE'}, project, 403)
        self.s.ok('PATCH', base + self.a['mission'] + '/renewals/' + rid, {'status': 'VALIDE'}, admin)
        import base64
        self.s.ok('POST', '/api/admin/documents', dict(category='CONTRAT', entity_id=self.b['mission'], title='X', previous_id=self.a['document'],
                  content=base64.b64encode(b'%PDF-1.4\nz\n%%EOF').decode()), admin, 400)
        self.s.ok('POST', '/api/admin/documents', dict(category='CONTRAT', entity_id=self.b['quote'], title='X',
                  content=base64.b64encode(b'%PDF-1.4\nz\n%%EOF').decode()), admin, 400)


if __name__ == '__main__':
    unittest.main()
