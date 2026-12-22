"""DSIG PROD public contact service (V174) — one public endpoint, nothing else.

Architecture: the public website container (its own Caddy, not the shared proxy) forwards
POST /api/contact to this service on the private `edge` network. No REC code, database,
token or admin API is reachable from here.

Safety gates
- Submissions are refused (503) unless DSIG_CONTACT_ENABLED=1, which the operator sets only
  after the legal validations (V161) and the human approvals.
- Personal data is encrypted at rest (Fernet, DSIG_CONTACT_KEY); only the request type, date,
  language and status are stored in clear for statistics.
- The four-field form (V362) is refused unless DSIG_CONTACT_SHORT_FORM=1.
- Strict input validation (shared contact_form module), JSON only, 8 KB max, exact Origin,
  honeypot, per-client and global rate limits, duplicate-submission detection.
- The internal notification carries no personal data; it is queued and retried separately,
  so a mail outage never loses a request nor shows an error to the visitor.
- Logs never contain bodies, query strings or IP addresses.

Operator commands (inside the container, no network exposure):
  --list | --show ID | --set-status ID STATUS | --erase ID | --purge [--apply] | --notify (JSON config on stdin)
  --metrics | --export-crm (encrypted bundle on stdout) | --confirm-crm (encrypted receipt on stdin)
"""
import argparse
import hashlib
import json
import os
import re
import socket
import sqlite3
import sys
import time
import urllib.request
import uuid
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore, Lock, Timer

from cryptography.fernet import Fernet, InvalidToken

import contact_form
import contact_reply

STATUSES = ('NOUVELLE', 'EN_COURS', 'REPONDUE', 'CLOSE')
MAX_BODY = 8192
CLIENT_LIMIT, CLIENT_WINDOW = 5, 600        # 5 requests per client per 10 minutes
GLOBAL_LIMIT, GLOBAL_WINDOW = 60, 3600      # 60 requests per hour for the whole service
DUPLICATE_WINDOW = 600                      # same email + message within 10 minutes -> same reference
ERASED = '[supprimé]'
RESEND_URL = 'https://api.resend.com/emails'
# Sent when the request is stored, before any notification: say "recorded", not "received".
# No reference in the visitor-facing text: the owner does not want the UUID shown (21/12/2026).
ACK = {'fr': 'Votre demande est enregistrée.', 'en': 'Your request has been recorded.'}


def db_path():
    return os.environ.get('DSIG_CONTACT_DB', '/data/contact.sqlite3')


def connect():
    db = sqlite3.connect(db_path(), timeout=10)
    db.execute('''CREATE TABLE IF NOT EXISTS contact_requests (
        id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, besoin TEXT NOT NULL,
        language TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'NOUVELLE', fingerprint TEXT NOT NULL,
        payload BLOB, erased_at TEXT)''')
    db.execute('CREATE INDEX IF NOT EXISTS contact_requests_fingerprint ON contact_requests(fingerprint,created_at)')
    db.execute('''CREATE TABLE IF NOT EXISTS contact_notifications (
        request_id TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT 'PENDING', attempts INTEGER NOT NULL DEFAULT 0,
        next_attempt REAL NOT NULL DEFAULT 0, provider_id TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS contact_audit (
        id INTEGER PRIMARY KEY, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, actor TEXT NOT NULL,
        action TEXT NOT NULL, request_id TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS contact_transfers (
        request_id TEXT PRIMARY KEY, state TEXT NOT NULL CHECK (state IN ('EXPORTED','TRANSFERRED','REJECTED')),
        exports INTEGER NOT NULL DEFAULT 1, exported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        transferred_at TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS contact_acknowledgements (
        request_id TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT 'PENDING', attempts INTEGER NOT NULL DEFAULT 0,
        next_attempt REAL NOT NULL DEFAULT 0, address_hash TEXT, sent_at REAL, provider_id TEXT)''')
    if db.in_transaction:
        db.commit()
    return db


def cipher():
    key = os.environ.get('DSIG_CONTACT_KEY', '')
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError):
        raise SystemExit('DSIG_CONTACT_KEY manquante ou invalide (clé Fernet requise).')


def fingerprint(values):
    return hashlib.sha256((values['email'].casefold() + '\n' + values['message']).encode()).hexdigest()


def audit(db, actor, action, rid):
    db.execute('INSERT INTO contact_audit(actor,action,request_id) VALUES (?,?,?)', (actor, action, rid))


def store(values, language, fernet, now=None):
    """Persist one validated request. Returns (reference, created)."""
    now = now or time.time()
    fp = fingerprint(values)
    since = datetime.fromtimestamp(now - DUPLICATE_WINDOW, timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        existing = db.execute('SELECT id FROM contact_requests WHERE fingerprint=? AND created_at>=? AND erased_at IS NULL',
                              (fp, since)).fetchone()
        if existing:
            return existing[0], False
        rid = str(uuid.uuid4())
        personal = {k: values[k] for k in ('nom', 'org', 'email', 'telephone', 'solution', 'message')}
        db.execute('INSERT INTO contact_requests(id,besoin,language,fingerprint,payload) VALUES (?,?,?,?,?)',
                   (rid, values['besoin'], language, fp, fernet.encrypt(json.dumps(personal).encode())))
        db.execute('INSERT INTO contact_notifications(request_id,next_attempt) VALUES (?,?)', (rid, now))
        db.execute('INSERT INTO contact_acknowledgements(request_id,next_attempt) VALUES (?,?)', (rid, now))
        audit(db, 'public', 'DEMANDE_RECUE', rid)
    return rid, True


class RateLimiter:
    def __init__(self):
        self.lock, self.clients, self.all = Lock(), defaultdict(deque), deque()

    def allow(self, client, now=None):
        now = now or time.time()
        with self.lock:
            for bucket, window in ((self.clients[client], CLIENT_WINDOW), (self.all, GLOBAL_WINDOW)):
                while bucket and now - bucket[0] > window:
                    bucket.popleft()
            if len(self.clients[client]) >= CLIENT_LIMIT or len(self.all) >= GLOBAL_LIMIT:
                return False
            self.clients[client].append(now)
            self.all.append(now)
            if len(self.clients) > 10000:  # bound memory
                for key in [k for k, v in self.clients.items() if not v]:
                    del self.clients[key]
            return True


LIMITER = RateLimiter()


class BoundedServer(ThreadingHTTPServer):
    """At most MAX_HANDLERS simultaneous requests; extra connections are closed at once."""
    daemon_threads = True
    MAX_HANDLERS = 32

    def __init__(self, *args, **kwargs):
        self.slots = BoundedSemaphore(self.MAX_HANDLERS)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # The default prints a traceback with the client IP address: keep logs free of personal data.
        sys.stderr.write('connexion interrompue' + chr(10))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects: urllib would resend the Authorization header to the new location."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def client_address(handler):
    """Visitor IP from X-Forwarded-For, counting only the trusted proxy hops (shared proxy + website)."""
    hops = int(os.environ.get('DSIG_TRUSTED_HOPS', '2'))
    chain = [x.strip() for x in handler.headers.get('X-Forwarded-For', '').split(',') if x.strip()]
    return chain[-hops] if len(chain) >= hops else handler.client_address[0]


REQUEST_BUDGET = 10  # seconds per connection, whatever the client does (slow headers or body)


class Handler(BaseHTTPRequestHandler):
    server_version = 'dsig-contact'
    sys_version = ''
    timeout = 5  # per socket read; REQUEST_BUDGET caps the whole connection (slowloris)

    def setup(self):
        super().setup()
        self._deadline = Timer(REQUEST_BUDGET, self._expire)
        self._deadline.daemon = True
        self._deadline.start()

    def _expire(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self._deadline.cancel()
        try:
            super().finish()
        except OSError:
            pass

    def log_message(self, fmt, *args):  # no bodies, query strings or IP addresses
        sys.stderr.write('%s %s\n' % (self.command, args[1] if len(args) > 1 else '-'))

    def reply(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/healthz':
            return self.reply(200, {'status': 'ok', 'accepting': os.environ.get('DSIG_CONTACT_ENABLED') == '1'})
        return self.reply(404, {'error': 'Introuvable.'})

    def do_POST(self):
        if self.path != '/api/contact':
            return self.reply(404, {'error': 'Introuvable.'})
        if os.environ.get('DSIG_CONTACT_ENABLED') != '1':
            return self.reply(503, {'error': 'Le formulaire n’est pas encore ouvert. Écrivez-nous par e-mail.'})
        origin = os.environ.get('DSIG_CONTACT_ORIGIN', 'https://dsig-consulting.com')
        if self.headers.get('Origin') != origin or self.headers.get('Sec-Fetch-Site') == 'cross-site':
            return self.reply(403, {'error': 'Origine non autorisée.'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY or self.headers.get_content_type() != 'application/json':
            return self.reply(400, {'error': 'Demande invalide.'})
        raw = self.rfile.read(length)
        if not LIMITER.allow(client_address(self)):
            return self.reply(429, {'error': 'Trop de demandes. Réessayez dans quelques minutes.'})
        try:
            def unique_pairs(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError("Demande invalide.")
                    result[key] = value
                return result
            payload = json.loads(raw, object_pairs_hook=unique_pairs)
            if isinstance(payload, dict) and payload.get('website'):
                # Honeypot: answer like a success, store nothing.
                return self.reply(201, {'id': str(uuid.uuid4()), 'message': ACK['fr']})
            if os.environ.get('DSIG_CONTACT_SHORT_FORM') == '1' and isinstance(payload, dict) and 'sujet' in payload:
                values = contact_form.validate_short(payload)
            else:
                values = contact_form.validate(payload, needs=contact_form.PUBLIC_NEEDS, demo_requires_solution=False)
        except (ValueError, TypeError, UnicodeDecodeError, RecursionError) as error:
            message = str(error) if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError) else 'Demande invalide.'
            return self.reply(400, {'error': message})
        language = payload.get('language', 'fr')
        try:
            rid, created = store(values, language, cipher())
        except sqlite3.Error:
            return self.reply(503, {'error': 'Service momentanément indisponible. Écrivez-nous par e-mail.'})
        return self.reply(201 if created else 200, {'id': rid, 'message': ACK[language]})


# ----- notifications (no personal data) -----

def notify(config, deliver=None, limit=20, now=None):
    """Send pending internal notifications. Config: api_key, sender, recipients (list)."""
    recipients = config.get('recipients')
    if not isinstance(recipients, list) or not 0 < len(recipients) <= 5 or not all(
            isinstance(x, str) and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', x) for x in recipients):
        raise ValueError('recipients invalides')
    deliver = deliver or resend
    now = now or time.time()
    counts = {'sent': 0, 'retry': 0, 'failed': 0}
    with connect() as db:
        rows = db.execute('''SELECT n.request_id,n.attempts,r.besoin,r.created_at FROM contact_notifications n
            JOIN contact_requests r ON r.id=n.request_id WHERE n.state='PENDING' AND n.next_attempt<=? ORDER BY n.next_attempt LIMIT ?''',
                          (now, limit)).fetchall()
    for rid, attempts, besoin, created in rows:
        subject = f'[DSIG] Nouvelle demande de contact — {besoin}'
        text = f'Nouvelle demande reçue le {created} UTC.\nType : {besoin}\n\nConsultation sur le serveur (commande --list, puis --show). Aucune donnée personnelle dans cet e-mail.'
        try:
            provider = deliver(config, rid, subject, text)
        except (OSError, ValueError, KeyError):
            state = 'FAILED' if attempts >= 7 else 'PENDING'
            with connect() as db:
                db.execute('UPDATE contact_notifications SET attempts=attempts+1,state=?,next_attempt=? WHERE request_id=?',
                           (state, now + 300 * 2 ** attempts, rid))
            counts['failed' if state == 'FAILED' else 'retry'] += 1
            continue
        with connect() as db:
            db.execute("UPDATE contact_notifications SET state='SENT',attempts=attempts+1,provider_id=? WHERE request_id=?", (provider, rid))
        counts['sent'] += 1
    return counts


ACK_MAX_AGE = 86400            # never acknowledge a request older than one day (e.g. when the feature is switched on)
ACK_PER_ADDRESS = 86400        # one acknowledgement per address per day: the form cannot flood a mailbox
ACK_DAILY_CAP = 50             # whole service, per rolling day


def acknowledge(config, fernet, deliver=None, limit=20, now=None):
    """Send the visitor's acknowledgement (contact_reply). Off unless config['acknowledgement'] is true."""
    if config.get('acknowledgement') is not True:
        return {'sent': 0, 'retry': 0, 'failed': 0, 'skipped': 0, 'disabled': True}
    sig = contact_reply.signature(config)
    deliver = deliver or resend_acknowledgement
    now = now or time.time()
    counts = {'sent': 0, 'retry': 0, 'failed': 0, 'skipped': 0}
    salt = hashlib.sha256(b'dsig-ack/' + os.environ.get('DSIG_CONTACT_KEY', '').encode()).digest()
    with connect() as db:
        rows = db.execute('''SELECT a.request_id,a.attempts,r.besoin,r.language,r.payload,
            CAST(strftime('%s',r.created_at) AS REAL) FROM contact_acknowledgements a JOIN contact_requests r ON r.id=a.request_id
            WHERE a.state='PENDING' AND a.next_attempt<=? ORDER BY a.next_attempt LIMIT ?''', (now, limit)).fetchall()
    for rid, attempts, besoin, language, payload, created in rows:
        def mark(state, **extra):
            sets = ','.join(['state=?'] + [f'{k}=?' for k in extra])
            with connect() as db:
                db.execute(f'UPDATE contact_acknowledgements SET {sets} WHERE request_id=?', (state, *extra.values(), rid))
        if payload is None or now - created > ACK_MAX_AGE:
            mark('SKIPPED'); counts['skipped'] += 1; continue
        try:
            email = json.loads(fernet.decrypt(payload))['email']
        except (InvalidToken, KeyError, ValueError):
            mark('SKIPPED'); counts['skipped'] += 1; continue
        address = hashlib.sha256(salt + email.casefold().encode()).hexdigest()
        with connect() as db:
            recent = db.execute("SELECT 1 FROM contact_acknowledgements WHERE state='SENT' AND address_hash=? AND sent_at>?",
                                (address, now - ACK_PER_ADDRESS)).fetchone()
            daily = db.execute("SELECT count(*) FROM contact_acknowledgements WHERE state='SENT' AND sent_at>?", (now - 86400,)).fetchone()[0]
        if recent:
            mark('SKIPPED', address_hash=address); counts['skipped'] += 1; continue
        if daily >= ACK_DAILY_CAP:
            mark('PENDING', next_attempt=now + 3600); counts['retry'] += 1; continue
        subject, text, html = contact_reply.render(besoin, language, sig)
        try:
            provider = deliver(config, rid, email, subject, text, html, sig['email'])
        except (OSError, ValueError, KeyError):
            mark('FAILED' if attempts >= 7 else 'PENDING', attempts=attempts + 1, next_attempt=now + 300 * 2 ** attempts)
            counts['failed' if attempts >= 7 else 'retry'] += 1
            continue
        mark('SENT', attempts=attempts + 1, provider_id=provider, address_hash=address, sent_at=now)
        counts['sent'] += 1
    return counts


def resend_acknowledgement(config, rid, to, subject, text, html, reply_to):
    message = {'from': config.get('acknowledgement_sender') or config['sender'], 'to': [to], 'reply_to': reply_to,
               'subject': subject, 'text': text, 'html': html}
    return _post_resend(config, message, 'dsig-contact-ack/' + rid)


def resend(config, rid, subject, text):
    message = {'from': config['sender'], 'to': config['recipients'], 'subject': subject, 'text': text}
    return _post_resend(config, message, 'dsig-contact/' + rid)


def _post_resend(config, message, idempotency):
    req = urllib.request.Request(RESEND_URL, data=json.dumps(message).encode(), method='POST',
                                 headers={'Authorization': 'Bearer ' + config['api_key'], 'Content-Type': 'application/json',
                                          'User-Agent': 'DSIG-CONTACT/1.0', 'Idempotency-Key': idempotency})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=15) as response:
        identifier = json.loads(response.read(4096))['id']
    if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,100}', identifier):
        raise ValueError('Invalid provider response')
    return identifier


# ----- transfer to the CRM (operator-driven, no network link with the CRM) -----

BUNDLE, RECEIPT = 'dsig-contact-bundle/1', 'dsig-contact-receipt/1'
TRANSFER_TTL = 86400
OUTCOMES = ('IMPORTED', 'ALREADY_IMPORTED', 'REJECTED')


def transfer_cipher():
    """Key shared with contact_import.py only; it must never be the at-rest key."""
    key = os.environ.get('DSIG_CONTACT_TRANSFER_KEY', '')
    if key and key == os.environ.get('DSIG_CONTACT_KEY', ''):
        raise SystemExit('DSIG_CONTACT_TRANSFER_KEY doit être différente de DSIG_CONTACT_KEY.')
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError):
        raise SystemExit('DSIG_CONTACT_TRANSFER_KEY manquante ou invalide (clé Fernet requise).')


def export_crm(fernet, transfer, limit=100):
    """Encrypted bundle of every request the CRM has not acknowledged yet.

    A request stays exportable until its receipt is confirmed, so a lost bundle or receipt is
    recovered by exporting again: the CRM import is idempotent on the request reference.
    """
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        rows = db.execute('''SELECT r.id,r.created_at,r.besoin,r.language,r.payload FROM contact_requests r
            LEFT JOIN contact_transfers t ON t.request_id=r.id
            WHERE r.erased_at IS NULL AND COALESCE(t.state,'')<>'TRANSFERRED'
            ORDER BY COALESCE(t.exports,0),r.created_at,r.id LIMIT ?''', (limit,)).fetchall()
        items = []
        for rid, created, besoin, language, payload in rows:
            try:
                personal = json.loads(fernet.decrypt(payload))
            except InvalidToken:
                raise SystemExit('Clé de déchiffrement incorrecte.')
            items.append(personal | {'id': rid, 'created_at': created, 'besoin': besoin, 'language': language})
            db.execute('''INSERT INTO contact_transfers(request_id,state) VALUES (?,'EXPORTED')
                ON CONFLICT(request_id) DO UPDATE SET state='EXPORTED',exports=exports+1,exported_at=CURRENT_TIMESTAMP''', (rid,))
            audit(db, 'operateur', 'EXPORTEE_CRM', rid)
    return transfer.encrypt(json.dumps({'kind': BUNDLE, 'items': items}).encode())


def confirm_crm(token, transfer):
    """Record the CRM receipt. Only requests the CRM reports as stored become TRANSFERRED."""
    try:
        receipt = json.loads(transfer.decrypt(token.strip(), ttl=TRANSFER_TTL))
    except InvalidToken:
        raise ValueError('accusé illisible, falsifié ou expiré')
    results = receipt.get('results') if isinstance(receipt, dict) and receipt.get('kind') == RECEIPT else None
    if not isinstance(results, dict) or any(value not in OUTCOMES for value in results.values()):
        raise ValueError('accusé invalide')
    counts = {'transferred': 0, 'already_confirmed': 0, 'rejected': 0}
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for rid, outcome in results.items():
            row = db.execute('SELECT state FROM contact_transfers WHERE request_id=?', (rid,)).fetchone()
            if not row:
                raise ValueError('accusé pour une demande jamais exportée')
            if row[0] == 'TRANSFERRED':
                counts['already_confirmed'] += 1
            elif outcome == 'REJECTED':
                db.execute("UPDATE contact_transfers SET state='REJECTED' WHERE request_id=?", (rid,))
                audit(db, 'operateur', 'REFUSEE_CRM', rid)
                counts['rejected'] += 1
            else:
                db.execute("UPDATE contact_transfers SET state='TRANSFERRED',transferred_at=CURRENT_TIMESTAMP WHERE request_id=?", (rid,))
                audit(db, 'operateur', 'TRANSFEREE_CRM', rid)
                counts['transferred'] += 1
    return counts


def metrics(db):
    """Aggregate counts, one per distinct stage. No personal data and no reference."""
    def count(sql):
        return db.execute('SELECT count(*) FROM ' + sql).fetchone()[0]
    notified = dict(db.execute('SELECT state,count(*) FROM contact_notifications GROUP BY state'))
    transfers = dict(db.execute('SELECT state,count(*) FROM contact_transfers GROUP BY state'))
    live = db.execute('''SELECT status,language,count(*) FROM contact_requests WHERE erased_at IS NULL
        GROUP BY status,language ORDER BY status,language''')
    return {
        'recorded': count('contact_requests'),
        'erased': count('contact_requests WHERE erased_at IS NOT NULL'),
        'by_status_language': [{'status': s, 'language': l, 'count': n} for s, l, n in live],
        'notification': {'pending': notified.get('PENDING', 0), 'accepted_by_provider': notified.get('SENT', 0),
                         'failed': notified.get('FAILED', 0),
                         'delivered': None},  # the provider acceptance is not a delivery proof
        'crm_transfer': {'awaiting_receipt': transfers.get('EXPORTED', 0), 'transferred': transfers.get('TRANSFERRED', 0),
                         'rejected': transfers.get('REJECTED', 0),
                         'never_exported': count('''contact_requests r WHERE r.erased_at IS NULL
                             AND NOT EXISTS(SELECT 1 FROM contact_transfers t WHERE t.request_id=r.id)''')},
        'qualified_by_sales': None,  # known only by the CRM
        'visitor_conversion': None,  # visits are not measured on the public site
    }


# ----- operator commands -----

def show(rid, fernet, actor='operateur'):
    with connect() as db:
        row = db.execute('SELECT id,created_at,besoin,language,status,payload,erased_at FROM contact_requests WHERE id=?', (rid,)).fetchone()
        if not row:
            raise LookupError(rid)
        audit(db, actor, 'DEMANDE_CONSULTEE', rid)
    data = {'id': row[0], 'created_at': row[1], 'besoin': row[2], 'language': row[3], 'status': row[4], 'erased_at': row[6]}
    if row[5] is not None:
        try:
            data.update(json.loads(fernet.decrypt(row[5])))
        except InvalidToken:
            raise SystemExit('Clé de déchiffrement incorrecte.')
    return data


def set_status(rid, status, actor='operateur'):
    if status not in STATUSES:
        raise ValueError(status)
    with connect() as db:
        if db.execute('UPDATE contact_requests SET status=? WHERE id=?', (status, rid)).rowcount != 1:
            raise LookupError(rid)
        audit(db, actor, 'STATUT_' + status, rid)


def erase(rid, actor='operateur', reason='EFFACEMENT'):
    with connect() as db:
        if not db.execute('SELECT 1 FROM contact_requests WHERE id=?', (rid,)).fetchone():
            raise LookupError(rid)
        done = db.execute("UPDATE contact_requests SET payload=NULL,fingerprint=?,erased_at=CURRENT_TIMESTAMP WHERE id=? AND erased_at IS NULL",
                          (ERASED, rid)).rowcount == 1
        if done:
            audit(db, actor, reason, rid)
    return done


def purge(apply=False, today=None, days=None):
    days = days or int(os.environ.get('DSIG_CONTACT_RETENTION_DAYS', '1095'))
    if not 30 <= days <= 3650:
        raise ValueError('DSIG_CONTACT_RETENTION_DAYS hors bornes (30–3650)')
    limit = ((today or date.today()) - timedelta(days=days)).isoformat()
    with connect() as db:
        ids = [r[0] for r in db.execute("SELECT id FROM contact_requests WHERE erased_at IS NULL AND date(created_at)<?", (limit,))]
    erased = sum(erase(rid, 'SYSTEME:conservation', 'ANONYMISEE_CONSERVATION') for rid in ids) if apply else 0
    return {'retention_days': days, 'eligible': len(ids), 'erased': erased, 'applied': apply}


def main(argv=None):
    parser = argparse.ArgumentParser(description='DSIG PROD contact service')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--list', action='store_true')
    group.add_argument('--show')
    group.add_argument('--set-status', nargs=2, metavar=('ID', 'STATUS'))
    group.add_argument('--erase')
    group.add_argument('--purge', action='store_true')
    group.add_argument('--notify', action='store_true')
    group.add_argument('--metrics', action='store_true')
    group.add_argument('--export-crm', action='store_true')
    group.add_argument('--confirm-crm', action='store_true')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--port', type=int, default=8090)
    args = parser.parse_args(argv)
    if args.apply and not args.purge:
        parser.error('--apply exige --purge')
    if args.list:
        with connect() as db:
            for row in db.execute('SELECT id,created_at,besoin,language,status,erased_at IS NOT NULL FROM contact_requests ORDER BY created_at DESC LIMIT 200'):
                print(json.dumps(dict(zip(('id', 'created_at', 'besoin', 'language', 'status', 'erased'), row)), ensure_ascii=False))
        return
    try:
        if args.show:
            print(json.dumps(show(args.show, cipher()), ensure_ascii=False, indent=1))
        elif args.set_status:
            set_status(*args.set_status)
            print('OK')
        elif args.erase:
            print('EFFACEE' if erase(args.erase) else 'DEJA_EFFACEE')
            with connect() as db:
                if db.execute('SELECT 1 FROM contact_transfers WHERE request_id=?', (args.erase,)).fetchone():
                    print('Demande déjà exportée : effacer aussi la copie du CRM (même référence).', file=sys.stderr)
        elif args.purge:
            print(json.dumps(purge(apply=args.apply)))
        elif args.notify:
            config = json.loads(sys.stdin.read(8192))
            result = notify(config)
            if config.get('acknowledgement') is True:
                result['acknowledgements'] = acknowledge(config, cipher())
            print(json.dumps(result))
        elif args.metrics:
            with connect() as db:
                print(json.dumps(metrics(db), ensure_ascii=False))
        elif args.export_crm:
            print(export_crm(cipher(), transfer_cipher()).decode())
        elif args.confirm_crm:
            print(json.dumps(confirm_crm(sys.stdin.read(1 << 20).encode(), transfer_cipher())))
        else:
            cipher()  # refuse to start without a valid key
            connect().close()
            server = BoundedServer(('0.0.0.0' if os.environ.get('DSIG_CONTAINER') == '1' else '127.0.0.1', args.port), Handler)
            server.serve_forever()
    except LookupError:
        raise SystemExit('Demande introuvable.')
    except ValueError as error:
        raise SystemExit(f'Paramètre invalide : {error}')


if __name__ == '__main__':
    main()
