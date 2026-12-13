#!/usr/bin/env python3
"""Measure the REC business evidence checks against a running DSIG instance.

Loopback HTTP only, synthetic organisations only. Produces an unsigned document; a check is
true only when every probe registered for it ran and held. Nothing here authorises anything.

  provision  create the synthetic organisations and accounts (bootstrap token on private input)
  run        measure; bound to a live generation (--manifest) or --candidate on an isolated instance
"""
import argparse
import base64
import hashlib
import http.client
import json
import os
import re
import secrets
import stat
import struct
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rec_business_evidence import CHECKS, FIELDS  # noqa: E402
from rec_registry_reader import decode  # noqa: E402
from rec_transaction_journal import digest  # noqa: E402

ORIGIN = 'https://rec.dsig-consulting.com'
PREFIX = 'SYNTHETIC ACCEPTANCE '
ROLES = {'admin': 'ADMIN', 'finance': 'COMPTABLE', 'auditor': 'AUDITEUR',
         'commercial': 'COMMERCIAL', 'client_a': 'CLIENT', 'client_b': 'CLIENT'}
PAGES = ('index.html', 'en.html', 'expertise.html', 'expertise-en.html', 'mentions-legales.html',
         'legal-en.html', 'confidentialite.html', 'privacy-en.html')
LIMIT = 8 * 1024 * 1024
READ = {
    'authentication': ('ready', 'nominal_sessions', 'cookie_attributes', 'identity', 'wrong_password',
                       'missing_otp', 'replayed_otp', 'forged_session', 'logout_revokes'),
    'tenant_isolation': ('contracts', 'invoices', 'search_escape', 'scope_override', 'object_ids'),
    'cms_read': ('pages', 'headers', 'unpublished'),
    'crm_read': ('directory', 'overview', 'opportunity', 'search', 'denied'),
    'finance_reconciliation': ('ledger', 'receivables', 'contracts', 'portal', 'overview', 'cash',
                               'consolidation', 'conflicts'),
    'documents_read': ('listing', 'download', 'unknown', 'denied'),
    'rbac_negative': ('anonymous', 'forged', 'roles'),
    'audit_read': ('failed_login', 'refusal', 'document', 'order', 'denied'),
}
WRITE = {'tenant_isolation': ('ticket_scope', 'ticket_isolated'),
         'rbac_negative': ('write_roles', 'missing_origin', 'cross_site')}
FORBIDDEN = {
    'finance': ('crm', 'requests', 'quotes', 'accounts', 'audit', 'documents', 'direction', 'client-portal'),
    'auditor': ('crm', 'requests', 'quotes', 'billing', 'missions', 'accounts', 'documents', 'client-portal'),
    'commercial': ('billing', 'direction', 'accounts', 'audit', 'documents', 'missions', 'recruitment', 'client-portal'),
    'client_a': ('crm', 'requests', 'quotes', 'billing', 'missions', 'direction', 'accounts', 'audit', 'documents',
                 'tenders', 'consultants', 'alerts', 'notifications', 'recruitment', 'my-activity'),
}


class Client:
    """One fixed loopback endpoint; no redirects, no proxy."""

    def __init__(self, base='http://127.0.0.1:8300', origin=ORIGIN):
        url = urlsplit(base)
        if (url.scheme != 'http' or url.hostname != '127.0.0.1' or url.username or url.password
                or url.path not in ('', '/') or url.query or url.fragment):
            raise ValueError('loopback base URL required')
        self.port = url.port or 80
        if origin != ORIGIN and origin != f'http://127.0.0.1:{self.port}':
            raise ValueError('unexpected origin')
        self.origin = origin

    def call(self, method, path, payload=None, session=None, *, token=None, headers=None):
        head = {'Host': urlsplit(self.origin).netloc}
        if self.origin.startswith('https:'):
            head['X-Forwarded-Proto'] = 'https'
        if payload is not None:
            head['Content-Type'] = 'application/json'
        if method != 'GET':
            head['Origin'] = self.origin
        if path.startswith('/api/auth/'):
            head['X-DSIG-Session'] = 'cookie'
        if session is not None:
            head.update({'Authorization': 'Bearer session', 'Cookie': 'dsig_session=' + session})
        if token is not None:
            head['Authorization'] = 'Bearer ' + token
        head.update(headers or {})
        head = {k: v for k, v in head.items() if v is not None}
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        try:
            connection.request(method, path, None if payload is None else json.dumps(payload), head)
            response = connection.getresponse()
            raw = response.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise ValueError('oversized response')
            return response.status, raw, response.headers
        finally:
            connection.close()

    def json(self, path, session):
        status, raw, _ = self.call('GET', path, session=session)
        if status != 200:
            raise ValueError('unexpected status')
        return json.loads(raw)

    def status(self, method, path, payload=None, session=None, **extra):
        return self.call(method, path, payload, session, **extra)[0]


def totp(secret, step):
    raw = hmac_sha1(base64.b32decode(secret), struct.pack('>Q', step))
    offset = raw[-1] & 15
    return str((int.from_bytes(raw[offset:offset + 4], 'big') & 0x7fffffff) % 1000000).zfill(6)


def hmac_sha1(key, data):
    import hmac
    return hmac.new(key, data, 'sha1').digest()


def read_secret(path):
    """Private JSON from stdin ('-') or an owner-only 0600 regular file."""
    if path == '-':
        return decode(sys.stdin.read(65536))
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 65536):
            raise ValueError('unsafe private file')
        return decode(source.read(65537))


def write_private(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as target:
        os.fchmod(target.fileno(), 0o600)
        json.dump(value, target, sort_keys=True, separators=(',', ':'))
        target.write('\n')
        target.flush()
        os.fsync(target.fileno())


def check_scenario(data):
    if set(data) != {'schema', 'accounts', 'a', 'b', 'document'} or data['schema'] != 1 or set(data['accounts']) != set(ROLES):
        raise ValueError('scenario schema')
    for account in data['accounts'].values():
        if set(account) != {'username', 'password', 'totp_secret'} or not all(isinstance(v, str) and v for v in account.values()):
            raise ValueError('scenario account')
    keys = {'name', 'organization_id', 'opportunity_id', 'quote_id', 'mission_id', 'invoice_id',
            'contract', 'invoice', 'payment', 'currency', 'amount', 'paid'}
    for side in ('a', 'b'):
        item = data[side]
        if set(item) != keys or not all(isinstance(v, str) and v for v in item.values()) or not item['name'].startswith(PREFIX):
            raise ValueError('scenario organisation')
        if not 0 < Decimal(item['paid']) < Decimal(item['amount']):
            raise ValueError('scenario amounts')
    if any(data['a'][k] == data['b'][k] for k in keys - {'currency', 'amount'}):
        raise ValueError('scenario organisations not distinct')
    if set(data['document']) != {'id', 'sha256'} or not re.fullmatch(r'[0-9a-f]{64}', data['document']['sha256']):
        raise ValueError('scenario document')
    return data


class Acceptance:
    def __init__(self, client, scenario, *, dist=ROOT / 'dist', write=False):
        self.c, self.s, self.dist, self.write = client, check_scenario(scenario), Path(dist), write
        self.results = {c: dict.fromkeys(READ[c] + WRITE.get(c, ()), False) for c in CHECKS}
        self.sessions, self.codes, self.cookies = {}, {}, []

    def probe(self, check, name, function):
        if name not in self.results[check]:
            raise ValueError('unregistered probe')
        try:
            self.results[check][name] = function() is True
        except Exception:
            self.results[check][name] = False

    def checks(self):
        return {c: bool(r) and all(v is True for v in r.values()) for c, r in sorted(self.results.items())}

    def login(self, name):
        account = self.s['accounts'][name]
        code = totp(account['totp_secret'], int(time.time()) // 30)
        status, raw, headers = self.c.call('POST', '/api/auth/login', dict(
            username=account['username'], password=account['password'], otp=code))
        if status != 200 or 'token' in json.loads(raw):
            return
        cookie = headers.get('Set-Cookie', '')
        match = re.match(r'dsig_session=(dsig_[A-Za-z0-9_-]{43});', cookie)
        if match:
            self.sessions[name], self.codes[name] = match[1], code
            self.cookies.append(cookie)

    def all_items(self, path, session, size=50):
        items, page, sep = [], 1, '&' if '?' in path else '?'
        while page <= 400:
            data = self.c.json(f'{path}{sep}page={page}&page_size={size}', session)
            items += data['items']
            if len(items) >= data['total']:
                if len(items) != data['total']:
                    raise ValueError('inconsistent total')
                return items, data
            if not data['items']:
                raise ValueError('truncated listing')
            page += 1
        raise ValueError('listing too large')

    def run(self):
        try:
            self.login('auditor')
            baseline = -1
            try:
                baseline = self.c.json('/api/admin/audit?size=10', self.sessions['auditor'])['snapshot']
            except Exception:
                pass
            for name in ROLES:
                if name not in self.sessions:
                    try:
                        self.login(name)
                    except Exception:
                        pass
            self.authentication()
            self.tenants()
            self.cms()
            self.crm()
            self.finance()
            self.documents()
            self.rbac()
            self.audit(baseline)
        except Exception:
            pass
        self.logout()
        return self.checks()

    def authentication(self):
        p = lambda name, f: self.probe('authentication', name, f)
        admin = self.s['accounts']['admin']

        def attempt(**values):
            return self.c.status('POST', '/api/auth/login', dict(username=admin['username'], password=admin['password']) | values)
        p('ready', lambda: json.loads(self.c.call('GET', '/api/ready')[1]) == {'status': 'ready'}
            and json.loads(self.c.call('GET', '/api/health')[1])['status'] == 'ok')
        p('nominal_sessions', lambda: set(self.sessions) == set(ROLES) and len(set(self.sessions.values())) == len(ROLES))
        wanted = {'HttpOnly', 'SameSite=Strict', 'Path=/'} | ({'Secure'} if self.c.origin.startswith('https:') else set())
        p('cookie_attributes', lambda: len(self.cookies) == len(ROLES)
            and all(wanted <= {x.strip() for x in c.split(';')} for c in self.cookies))

        def identity():
            for name, role in ROLES.items():
                me = self.c.json('/api/auth/me', self.sessions[name])
                if me['role'] != role or me['mfa_enabled'] is not True or not me['permissions']:
                    return False
            return True
        p('identity', identity)
        fresh = totp(admin['totp_secret'], int(time.time()) // 30 + 1)
        p('wrong_password', lambda: attempt(password=secrets.token_urlsafe(24), otp=fresh) == 401)
        p('missing_otp', lambda: attempt() == 401)
        p('replayed_otp', lambda: attempt(otp=self.codes['admin']) == 401)
        p('forged_session', lambda: self.c.status('GET', '/api/auth/me', session='dsig_' + secrets.token_urlsafe(32)) == 401
            and self.c.status('GET', '/api/auth/me') == 401)

    def logout(self):
        def revoke():
            if set(self.sessions) != set(ROLES):
                return False
            for session in self.sessions.values():
                if self.c.status('POST', '/api/auth/logout', {}, session) != 200:
                    return False
                if self.c.status('GET', '/api/auth/me', session=session) != 401:
                    return False
            return True
        self.probe('authentication', 'logout_revokes', revoke)
        for session in self.sessions.values():
            try:
                self.c.status('POST', '/api/auth/logout', {}, session)
            except Exception:
                pass

    def portal(self, side, query):
        data = self.c.json('/api/admin/client-portal?' + query, self.sessions['client_' + side])
        if data['organization'] != self.s[side]['name']:
            raise ValueError('foreign organisation')
        return data

    def tenants(self):
        p = lambda name, f: self.probe('tenant_isolation', name, f)
        refs = lambda side, kind: [r['reference'] for r in self.portal(side, 'kind=' + kind)['items']]
        p('contracts', lambda: all(refs(x, 'contracts') == [self.s[x]['contract']] for x in 'ab'))
        p('invoices', lambda: all(refs(x, 'invoices') == [self.s[x]['invoice']] for x in 'ab'))

        def escape():
            for side, other in ('ab', 'ba'):
                for kind, key in (('contracts', 'contract'), ('invoices', 'invoice'), ('invoices', 'payment')):
                    if self.portal(side, f'kind={kind}&q={quote(self.s[side][key])}')['total'] != 1:
                        return False
                    if self.portal(side, f'kind={kind}&q={quote(self.s[other][key])}')['total'] != 0:
                        return False
            return True
        p('search_escape', escape)
        p('scope_override', lambda: all(self.c.status('GET', '/api/admin/client-portal?organization_id='
            + self.s[o]['organization_id'], session=self.sessions['client_' + s]) == 400 for s, o in ('ab', 'ba')))

        def objects():
            for side, other in ('ab', 'ba'):
                o = self.s[other]
                for path in ('crm/organizations/' + o['organization_id'] + '/overview', 'quotes/' + o['quote_id'] + '/pdf',
                             'missions/' + o['mission_id'] + '/activity', 'missions/' + o['mission_id'] + '/renewals',
                             'documents/' + self.s['document']['id'], 'billing?q=' + quote(o['invoice']),
                             'crm/emails?opportunity_id=' + o['opportunity_id']):
                    if self.c.status('GET', '/api/admin/' + path, session=self.sessions['client_' + side]) != 403:
                        return False
            return True
        p('object_ids', objects)
        if not self.write:
            return
        path, nonce = '/api/admin/client-portal', secrets.token_hex(8)
        ticket = dict(title=PREFIX + nonce, description='Synthetic acceptance probe')
        a, b = self.sessions.get('client_a'), self.sessions.get('client_b')
        p('ticket_scope', lambda: self.c.status('POST', path, ticket | {
            'organization_id': self.s['b']['organization_id'], 'title': PREFIX + 'SCOPE'}, a) == 400)

        def isolated():
            status, raw, _ = self.c.call('POST', path, ticket, a)
            ident = json.loads(raw)['id']
            query = path + '?kind=tickets&q=' + nonce
            return (status == 201 and [t['id'] for t in self.c.json(query, a)['items']] == [ident]
                    and self.c.json(query, b)['total'] == 0)
        p('ticket_isolated', isolated)

    def cms(self):
        p = lambda name, f: self.probe('cms_read', name, f)

        def pages():
            for name in PAGES:
                status, raw, headers = self.c.call('GET', '/' + name)
                if (status != 200 or headers.get_content_type() != 'text/html'
                        or hashlib.sha256(raw).digest() != hashlib.sha256((self.dist / name).read_bytes()).digest()):
                    return False
            return self.c.call('GET', '/')[1] == (self.dist / 'index.html').read_bytes()
        p('pages', pages)

        def headers():
            for name in PAGES:
                h = self.c.call('GET', '/' + name)[2]
                csp = {x.strip() for x in h.get('Content-Security-Policy', '').split(';')}
                if (not {"default-src 'self'", "script-src 'self'", "frame-ancestors 'none'"} <= csp
                        or h.get('X-Content-Type-Options') != 'nosniff' or h.get('X-Frame-Options') != 'DENY'):
                    return False
            return True
        p('headers', headers)
        p('unpublished', lambda: all(self.c.status('GET', path) == 404 for path in (
            '/server.py', '/data/requests.sqlite3', '/..%2fserver.py', '/.env', '/fonts/', '/%2e%2e/server.py')))

    def crm(self):
        p = lambda name, f: self.probe('crm_read', name, f)
        s, api = self.sessions.get('commercial'), '/api/admin/crm'

        def directory():
            for x in 'ab':
                o = self.s[x]
                data = self.c.json(api + '/organizations?q=' + quote(o['name']), s)
                row = data['items'][0]
                if (data['total'], row['id'], row['name'], row['kind'], row['opportunities']) != (1, o['organization_id'], o['name'], 'CLIENT', 1):
                    return False
            return True
        p('directory', directory)

        def overview():
            for x in 'ab':
                data = self.c.json(f"{api}/organizations/{self.s[x]['organization_id']}/overview", s)
                if ([o['id'] for o in data['opportunities']] != [self.s[x]['opportunity_id']]
                        or [q['id'] for q in data['quotes']] != [self.s[x]['quote_id']] or 'invoices' in data):
                    return False
            return True
        p('overview', overview)
        p('opportunity', lambda: all([o['id'] for o in self.c.json(api + '?q=' + quote(self.s[x]['name']), s)['items']]
                                     == [self.s[x]['opportunity_id']] for x in 'ab'))
        p('search', lambda: all('client.html?id=' + self.s[x]['organization_id'] in {
            r['url'] for r in self.c.json(api + '/search?q=' + quote(self.s[x]['name']), s)['items']} for x in 'ab'))
        p('denied', lambda: self.c.status('GET', api) == 401 and all(
            self.c.status('GET', api, session=self.sessions[n]) == 403 for n in ('finance', 'auditor', 'client_a')))

    def finance(self):
        p = lambda name, f: self.probe('finance_reconciliation', name, f)
        s, api, D = self.sessions.get('finance'), '/api/admin/billing', Decimal
        balance = lambda x: D(self.s[x]['amount']) - D(self.s[x]['paid'])

        def ledger():
            items, data = self.all_items(api, s)
            sums = {}
            for i in items:
                if D(i['amount']) - D(i['paid']) != D(i['balance']) or D(i['balance']) < 0:
                    return False
                t = sums.setdefault(i['currency'], [D(0)] * 3)
                for n, key in enumerate(('amount', 'paid', 'balance')):
                    t[n] += D(i[key])
            if sums != {c: [D(t[k]) for k in ('invoiced', 'paid', 'balance')] for c, t in data['totals'].items()}:
                return False
            known = {i['id']: i for i in items}
            return all((known[o['invoice_id']]['reference'], D(known[o['invoice_id']]['amount']), D(known[o['invoice_id']]['paid']),
                        known[o['invoice_id']]['currency']) == (o['invoice'], D(o['amount']), D(o['paid']), o['currency'])
                       for o in (self.s['a'], self.s['b']))
        p('ledger', ledger)

        def receivables():
            items, data = self.all_items(api + '/receivables', s)
            sums = {}
            for i in items:
                sums[i['currency']] = sums.get(i['currency'], D(0)) + D(i['balance'])
            known = {i['id']: D(i['balance']) for i in items}
            return (sums == {c: sum(map(D, b.values())) for c, b in data['aging'].items()}
                    and all(known[self.s[x]['invoice_id']] == balance(x) for x in 'ab'))
        p('receivables', receivables)

        def contracts():
            known = {i['mission_id']: i for i in self.all_items(api + '/contracts', s)[0]}
            for x in 'ab':
                row = known[self.s[x]['mission_id']]
                if (row['contract_ref'] != self.s[x]['contract'] or D(row['invoiced']) != D(self.s[x]['amount'])
                        or D(row['paid']) != D(self.s[x]['paid']) or D(row['balance']) != balance(x)
                        or D(row['earned']) - D(row['invoiced']) != D(row['remaining_billable'])):
                    return False
            return True
        p('contracts', contracts)

        def portal():
            for x in 'ab':
                row = self.portal(x, 'kind=invoices')['items'][0]
                if (D(row['amount']), D(row['paid']), D(row['balance'])) != (D(self.s[x]['amount']), D(self.s[x]['paid']), balance(x)):
                    return False
                if [(q['reference'], D(q['amount'])) for q in row['payments']] != [(self.s[x]['payment'], D(self.s[x]['paid']))]:
                    return False
            return True
        p('portal', portal)

        def overview():
            for x in 'ab':
                o = self.s[x]
                data = self.c.json(f"/api/admin/crm/organizations/{o['organization_id']}/overview", self.sessions['admin'])
                total = data['billing_totals'][o['currency']]
                if ([i['reference'] for i in data['invoices']] != [o['invoice']] or D(total['invoiced']) != D(o['amount'])
                        or D(total['balance']) != balance(x)):
                    return False
            return True
        p('overview', overview)

        def cash():
            totals = self.c.json(api, s)['totals']
            rows = self.c.json(api + '/expenses', s)['cash']
            return (all(D(r['received']) - D(r['outflows']) == D(r['net_flow'])
                        and D(r['received']) == D(r['mission_received']) + D(r['saas_received']) for r in rows)
                    and {r['currency']: D(r['mission_received']) for r in rows if D(r['mission_received'])}
                    == {c: D(t['paid']) for c, t in totals.items() if D(t['paid'])})
        p('cash', cash)

        def consolidation():
            data = self.c.json('/api/admin/direction/financial-consolidation', self.sessions['admin'])
            for r in data['annual'] + data['items']:
                if D(r['received']) != D(r['mission_received']) + D(r['saas_received']):
                    return False
                if not r['conflicts'] and (D(r['outflows']) != D(r['expenses']) + D(r['commission_paid']) - D(r['commission_overlap'])
                                           or D(r['net_flow']) != D(r['received']) - D(r['outflows'])):
                    return False
            return data['total'] >= len(data['items'])
        p('consolidation', consolidation)

        def conflicts():
            data = self.c.json(api + '/reconciliation', s)
            synthetic = {self.s[x][k] for x in 'ab' for k in ('payment', 'invoice')}
            return data['total'] >= len(data['items']) and not synthetic & {i['reference'] for i in data['items']}
        p('conflicts', conflicts)

    def documents(self):
        p = lambda name, f: self.probe('documents_read', name, f)
        s, api, doc = self.sessions.get('admin'), '/api/admin/documents', self.s['document']

        def listing():
            data = self.c.json(api + '?q=' + doc['id'], s)
            row = data['items'][0]
            return (data['total'], row['id'], row['sha256'], row['category'], row['entity_id']) == (
                1, doc['id'], doc['sha256'], 'DEVIS', self.s['a']['quote_id'])
        p('listing', listing)

        def download():
            status, raw, headers = self.c.call('GET', api + '/' + doc['id'], session=s)
            return (status == 200 and hashlib.sha256(raw).hexdigest() == doc['sha256']
                    and headers.get('Cache-Control') == 'no-store'
                    and headers.get('Content-Disposition', '').startswith('attachment;'))
        p('download', download)
        p('unknown', lambda: self.c.status('GET', api + '/00000000-0000-4000-8000-000000000000', session=s) == 404)
        p('denied', lambda: all(self.c.status('GET', path) == 401 and all(
            self.c.status('GET', path, session=self.sessions[n]) == 403 for n in ROLES if n != 'admin')
            for path in (api, api + '/' + doc['id'])))

    def rbac(self):
        p = lambda name, f: self.probe('rbac_negative', name, f)
        every = sorted({r for rs in FORBIDDEN.values() for r in rs})
        forged = 'dsig_' + secrets.token_urlsafe(32)
        p('anonymous', lambda: all(self.c.status('GET', '/api/admin/' + r) == 401 for r in every))
        p('forged', lambda: all(self.c.status('GET', '/api/admin/' + r, session=forged) == 401 for r in every))
        p('roles', lambda: all(self.c.status('GET', '/api/admin/' + r, session=self.sessions[n]) == 403
                               for n, rs in FORBIDDEN.items() for r in rs))
        if not self.write:
            return
        zero = '/00000000-0000-4000-8000-000000000000'
        targets = (('commercial', 'POST', 'accounts'), ('commercial', 'POST', 'billing/payments'),
                   ('commercial', 'POST', 'documents'), ('finance', 'POST', 'crm'), ('finance', 'PATCH', 'accounts' + zero),
                   ('auditor', 'POST', 'billing/invoices'), ('auditor', 'PATCH', 'accounts' + zero),
                   ('client_a', 'POST', 'billing/payments'), ('client_a', 'PATCH', 'crm/organizations' + zero),
                   ('client_a', 'POST', 'requests' + zero + '/erase'))
        p('write_roles', lambda: all(self.c.status(m, '/api/admin/' + r, {}, self.sessions[n]) == 403 for n, m, r in targets))
        # An authorised role, so that only the origin control can refuse.
        post = lambda **h: self.c.status('POST', '/api/admin/crm', {}, self.sessions['commercial'], headers=h)
        p('missing_origin', lambda: post(Origin=None) == 403 and post(Origin='https://invalid.example') == 403)
        p('cross_site', lambda: post(**{'Sec-Fetch-Site': 'cross-site'}) == 403)

    def audit(self, baseline):
        p = lambda name, f: self.probe('audit_read', name, f)
        s, users = self.sessions.get('auditor'), self.s['accounts']

        def recent(actor, action, resource):
            data = self.c.json(f"/api/admin/audit?size=100&action={action}&q={quote(users[actor]['username'])}", s)
            return baseline >= 0 and any(e['id'] > baseline and e['actor'] == users[actor]['username']
                                         and e['action'] == action and e['resource'] == resource for e in data['items'])
        p('failed_login', lambda: recent('admin', 'CONNEXION_REFUSEE', 'auth'))
        p('refusal', lambda: self.c.status('GET', '/api/admin/accounts', session=self.sessions['commercial']) == 403
            and recent('commercial', 'REFUSE', 'GET accounts'))
        p('document', lambda: recent('admin', 'DOCUMENT_TELECHARGE', self.s['document']['id']))

        def order():
            data = self.c.json('/api/admin/audit?size=100', s)
            ids = [e['id'] for e in data['items']]
            return (len(ids) > 1 and ids == sorted(set(ids), reverse=True) and ids[0] <= data['snapshot']
                    and baseline < data['snapshot'] and all(e['created_at'] for e in data['items']))
        p('order', order)
        p('denied', lambda: self.c.status('GET', '/api/admin/audit') == 401 and all(
            self.c.status('GET', '/api/admin/audit', session=self.sessions[n]) == 403 for n in ('commercial', 'finance', 'client_a')))


def produce(client, scenario, binding, *, write=False, dist=ROOT / 'dist', measure=None):
    """Unsigned business document bound to the generation measured before and after the probes."""
    if set(binding) != {'transaction_id', 'release_id', 'journal_head', 'generation_sha256'}:
        raise ValueError('binding schema')
    for key, pattern in (('transaction_id', '[0-9a-f]{32}'), ('release_id', '[0-9a-f]{40}'),
                         ('journal_head', '[0-9a-f]{64}'), ('generation_sha256', '[0-9a-f]{64}')):
        if not isinstance(binding[key], str) or not re.fullmatch(pattern, binding[key]):
            raise ValueError('binding value')
    acceptance = Acceptance(client, scenario, dist=dist, write=write)
    checks, stable = dict.fromkeys(sorted(CHECKS), False), False
    try:
        before = measure()
        if before == binding['generation_sha256']:
            checks = acceptance.run()
            stable = measure() == before
    except Exception:
        pass
    report = dict(binding, environment='REC', production_authorized=False,
                  checks={c: v is True and stable for c, v in checks.items()})
    if set(report) != FIELDS or set(report['checks']) != CHECKS:
        raise ValueError('report schema')
    return report, acceptance.results, stable


def candidate(client, scenario, release_id, *, write=False, dist=ROOT / 'dist'):
    """Pre-gate qualification; deliberately not the live evidence format."""
    if not re.fullmatch('[0-9a-f]{40}', release_id):
        raise ValueError('release')
    acceptance = Acceptance(client, scenario, dist=dist, write=write)
    checks = acceptance.run()
    return dict(scope='candidate_business_qualification', environment='REC', release_id=release_id, checks=checks,
                status='PASS' if set(checks) == CHECKS and all(v is True for v in checks.values()) else 'BLOCKED',
                operational_permit=False, production_authorized=False, live_business_verified=False), acceptance.results


def provision(client, token, *, pause=time.sleep):
    """Create two synthetic client organisations with a full contract-to-cash chain and six MFA accounts."""
    nonce, today = secrets.token_hex(5), datetime.now(timezone.utc).date().isoformat()
    attempts = []

    def call(method, path, payload, expected, session=None):
        if path.startswith('/api/auth/'):
            while len(attempts) >= 8 and time.monotonic() - attempts[-8] < 62:
                pause(1)
            attempts.append(time.monotonic())
            status, raw, headers = client.call(method, path, payload, session)
        else:
            status, raw, headers = client.call(method, path, payload, token=token)
        if status != expected:
            raise ValueError(f'provisioning refused: {method} {re.sub("[0-9a-f-]{36}", "ID", path)} {status}')
        return json.loads(raw), headers
    create = lambda path, payload: call('POST', '/api/admin/' + path, payload, 201)[0]['id']
    data = dict(schema=1, accounts={})
    for side, paid in (('a', '200'), ('b', '125')):
        name, ref = f'{PREFIX}{nonce} {side.upper()}', f'SYNTH-{nonce}-{side.upper()}'
        org = create('crm/organizations', dict(name=name, kind='CLIENT', country='', notes='Synthetic acceptance data'))
        opp = create('crm', dict(company=name, contact='', email='', title=ref, mode='REGIE', skills='', consultant_id='',
                                 next_action='', followup='', notes='', status='GAGNE', organization_id=org))
        quote_id = create('quotes', dict(opportunity_id=opp, title=ref, scope='Synthetic', mode='REGIE', currency='EUR',
                                         days='1', rate='500', daily_cost='300', expenses='0', fixed_price='0',
                                         status='PROPOSE', valid_until='2099-12-31', terms='Synthetic'))
        path = '/api/admin/quotes/' + quote_id
        for action in ('TRANSMIS', 'ACCEPTE'):
            call('POST', path + '/transmission', dict(version=1, action=action, evidence='Synthetic'), 200)
        consultant = create('consultants', dict(name=ref, email=f'{ref.lower()}@example.invalid', role='Synthetic', skills='None',
                                                location='', experience='', availability='', notes='', status='DISPONIBLE'))
        call('POST', path + '/contract', dict(version=2, reference=ref + '-CTR', signed_date=today, evidence='Synthetic'), 201)
        mission = create('missions', dict(quote_id=quote_id, consultant_id=consultant, contract_ref=ref + '-CTR',
                                          start_date=today, end_date='2099-12-31'))
        activity = create(f'missions/{mission}/activity', dict(work_date=today, worked='1', billable='1', expenses='0', description='Synthetic'))
        call('PATCH', '/api/admin/missions/activity/' + activity, {'status': 'VALIDE'}, 200)
        invoice = create('billing/invoices', dict(mission_id=mission, reference=ref + '-INV', amount='500', due_date='2099-12-31'))
        create('billing/payments', dict(invoice_id=invoice, reference=ref + '-PAY', amount=paid, paid_date=today))
        data[side] = dict(name=name, organization_id=org, opportunity_id=opp, quote_id=quote_id, mission_id=mission,
                          invoice_id=invoice, contract=ref + '-CTR', invoice=ref + '-INV', payment=ref + '-PAY',
                          currency='EUR', amount='500', paid=paid)
    pdf = f'%PDF-1.4\n% synthetic acceptance {nonce}\n%%EOF\n'.encode()
    data['document'] = dict(sha256=hashlib.sha256(pdf).hexdigest(), id=create('documents', dict(
        category='DEVIS', entity_id=data['a']['quote_id'], title=PREFIX + nonce, content=base64.b64encode(pdf).decode())))
    for name, role in ROLES.items():
        username, password = f'synth.{nonce}.{name}', secrets.token_urlsafe(24)
        account = dict(username=username, role=role, consultant_id='')
        if role == 'CLIENT':
            account['organization_id'] = data[name[-1]]['organization_id']
        key = call('POST', '/api/admin/accounts', account, 201)[0]['key']
        call('POST', '/api/auth/activate', dict(username=username, password=password, key=key), 200)
        _, headers = call('POST', '/api/auth/login', dict(username=username, password=password), 200)
        session = headers['Set-Cookie'].split(';')[0].split('=', 1)[1]
        secret = call('POST', '/api/auth/mfa-setup', dict(password=password), 200, session)[0]['secret']
        call('POST', '/api/auth/mfa-confirm', dict(code=totp(secret, int(time.time()) // 30)), 200, session)
        data['accounts'][name] = dict(username=username, password=password, totp_secret=secret)
    return check_scenario(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('action', choices=('provision', 'run'))
    parser.add_argument('--base-url', default='http://127.0.0.1:8300')
    parser.add_argument('--origin', default=ORIGIN)
    parser.add_argument('--private-input', required=True, help="owner-only 0600 JSON file, or '-' for stdin")
    parser.add_argument('--output', required=True, help='new private file')
    parser.add_argument('--write-probes', action='store_true', help='allow writes to the synthetic organisations')
    parser.add_argument('--candidate', action='store_true', help='isolated instance, no live binding')
    parser.add_argument('--dist', default=str(ROOT / 'dist'))
    parser.add_argument('--manifest')
    for name in ('transaction-id', 'release-id', 'journal-head', 'generation-sha256'):
        parser.add_argument('--' + name)
    args = parser.parse_args(argv)
    summary = dict(status='BLOCKED', scope='rec_business_acceptance', operational_permit=False, production_authorized=False)
    try:
        client, private = Client(args.base_url, args.origin), read_secret(args.private_input)
        if os.path.lexists(args.output):
            raise ValueError('output exists')
        if args.action == 'provision':
            if not args.write_probes or set(private) != {'admin_token'}:
                raise ValueError('provisioning requires --write-probes and an admin_token input')
            write_private(args.output, provision(client, private['admin_token']))
            summary['status'] = 'PASS'
        elif args.candidate:
            report, probes = candidate(client, private, args.release_id or '', write=args.write_probes, dist=args.dist)
            write_private(args.output, report)
            summary.update(status=report['status'], checks=report['checks'], probes=probes)
        else:
            from rec_backup_journal_gate import generation
            from rec_live_preflight import command
            manifest = decode(Path(args.manifest).read_bytes())
            binding = {k: getattr(args, k) for k in ('transaction_id', 'release_id', 'journal_head', 'generation_sha256')}
            if manifest['release_id'] != binding['release_id'] or manifest['git_commit'] != binding['release_id']:
                raise ValueError('manifest mismatch')
            report, probes, stable = produce(client, private, binding, write=args.write_probes, dist=args.dist,
                                             measure=lambda: digest(list(generation(manifest, command))))
            write_private(args.output, report)
            passed = all(v is True for v in report['checks'].values())
            summary.update(status='PASS' if passed else 'BLOCKED', checks=report['checks'], probes=probes,
                           generation_stable=stable, document_sha256=digest(report), signed=False)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, http.client.HTTPException, subprocess.SubprocessError) as exc:
        summary['error'] = str(exc) if str(exc).startswith('provisioning ') else type(exc).__name__
    print(json.dumps(summary, sort_keys=True))
    return 0 if summary['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
