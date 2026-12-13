"""Corrected receipts (V328), for mission and SaaS payments.

A recorded payment is never edited or deleted. A named finance user requests the right amount with a
reason and a supporting document; another named administrator approves. The approval books one counter-entry
(right amount minus current amount), dated on the day of approval: past months are not rewritten.

Every balance reads the two views below (payments plus approved counter-entries), never the source tables.
"""
import json
import text_search
import sqlite3
import uuid
from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import credit_notes
import crm

PAGE = 10
SOURCES = {'MISSION': ('payments', 'paid_date', 'payment_movements'), 'SAAS': ('saas_receipts', 'paid_on', 'saas_receipt_movements')}


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS payment_correction_requests(
        id TEXT PRIMARY KEY, source TEXT NOT NULL CHECK (source IN ('MISSION','SAAS')), payment_id TEXT NOT NULL,
        previous_amount TEXT NOT NULL, corrected_amount TEXT NOT NULL, delta TEXT NOT NULL,
        reason TEXT NOT NULL, evidence TEXT NOT NULL, actor_id TEXT NOT NULL, actor TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""CREATE TABLE IF NOT EXISTS payment_correction_decisions(
        request_id TEXT PRIMARY KEY REFERENCES payment_correction_requests(id),
        decision TEXT NOT NULL CHECK (decision IN ('APPROUVE','REJETE')), reason TEXT NOT NULL, booked_on TEXT NOT NULL,
        actor_id TEXT NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute('CREATE INDEX IF NOT EXISTS payment_correction_payment ON payment_correction_requests(source,payment_id)')
    db.execute('CREATE INDEX IF NOT EXISTS payments_invoice ON payments(invoice_id)')
    db.execute('CREATE INDEX IF NOT EXISTS saas_receipts_invoice ON saas_receipts(invoice_id)')
    for source, (table, day, view) in SOURCES.items():
        db.execute(f"""CREATE VIEW IF NOT EXISTS {view} AS
            SELECT id,invoice_id,reference,amount,{day} FROM {table}
            UNION ALL SELECT r.id,p.invoice_id,'Correction '||p.reference,r.delta,d.booked_on
            FROM {table} p JOIN payment_correction_requests r ON r.payment_id=p.id AND r.source='{source}'
            JOIN payment_correction_decisions d ON d.request_id=r.id AND d.decision='APPROUVE'""")


def current(db, source, payment):
    """Payment with its amount after approved corrections, or None."""
    table, day, _ = SOURCES[source]
    row = db.execute(f'SELECT invoice_id,amount FROM {table} WHERE id=?', (payment,)).fetchone()
    if not row:
        return None
    deltas = db.execute("""SELECT r.delta FROM payment_correction_requests r JOIN payment_correction_decisions d ON d.request_id=r.id
        WHERE r.source=? AND r.payment_id=? AND d.decision='APPROUVE'""", (source, payment)).fetchall()
    return {'invoice': row[0], 'amount': Decimal(row[1]) + sum((Decimal(x[0]) for x in deltas), Decimal(0))}


def pending(db, source, payment):
    return db.execute("""SELECT 1 FROM payment_correction_requests r WHERE r.source=? AND r.payment_id=?
        AND NOT EXISTS(SELECT 1 FROM payment_correction_decisions d WHERE d.request_id=r.id)""", (source, payment)).fetchone()


def terms(db, source, invoice):
    """Currency and open balance of the receivable."""
    if source == 'MISSION':
        currency, amount = db.execute('''SELECT q.currency,i.amount FROM invoices i JOIN missions m ON m.id=i.mission_id
            JOIN quotes q ON q.id=m.quote_id WHERE i.id=?''', (invoice,)).fetchone()
        return currency, credit_notes.balance(db, invoice, amount)
    sid, period = db.execute('SELECT subscription_id,period_start FROM saas_invoice_register WHERE id=?', (invoice,)).fetchone()
    details = crm.saas_invoice_details(db, sid, period, date.today().isoformat())
    return details['currency'], Decimal(details['balance'])


def listing(db, h, search, state, page):
    named = bool(h.actor_id)
    history = {}
    for r in db.execute("""SELECT r.*,d.decision,d.reason AS decision_reason,d.actor AS reviewer,d.booked_on
            FROM payment_correction_requests r LEFT JOIN payment_correction_decisions d ON d.request_id=r.id
            ORDER BY r.created_at DESC,r.rowid DESC""").fetchall():
        x = dict(r)
        author, key = x.pop('actor_id'), (x.pop('source'), x.pop('payment_id'))
        x['can_decide'] = named and h.role == 'ADMIN' and author != h.actor_id and not x['decision']
        history.setdefault(key, []).append(x)
    waiting = {key for key, entries in history.items() if any(not x['decision'] for x in entries)}
    items = []
    for r in db.execute("""SELECT 'MISSION' AS source,p.id AS payment_id,p.reference,i.reference AS invoice_reference,o.company,q.currency,
            p.amount,p.paid_date AS paid_on FROM payments p JOIN invoices i ON i.id=p.invoice_id JOIN missions m ON m.id=i.mission_id
            JOIN quotes q ON q.id=m.quote_id JOIN opportunities o ON o.id=m.opportunity_id
            UNION ALL SELECT 'SAAS',r.id,r.reference,i.reference,o.company,b.currency,r.amount,r.paid_on FROM saas_receipts r
            JOIN saas_invoice_register i ON i.id=r.invoice_id
            JOIN saas_billing_preparations b ON b.subscription_id=i.subscription_id AND b.period_start=i.period_start
            JOIN saas_subscriptions s ON s.id=i.subscription_id JOIN saas_offers f ON f.id=s.offer_id
            JOIN opportunities o ON o.id=f.opportunity_id ORDER BY paid_on DESC,payment_id"""):
        x = dict(r)
        key = (x['source'], x['payment_id'])
        if search not in text_search.fold(' '.join(x[k] for k in ('reference', 'invoice_reference', 'company', 'currency'))):
            continue
        if state == 'PENDING' and key not in waiting or state == 'CORRECTED' and key not in history:
            continue
        x['history'] = history.get(key, [])
        x['current_amount'] = str(Decimal(x['amount']) + sum((Decimal(e['delta']) for e in x['history'] if e['decision'] == 'APPROUVE'), Decimal(0)))
        x['can_propose'] = named and h.role in ('ADMIN', 'COMPTABLE') and key not in waiting
        items.append(x)
    return {'items': items[(page - 1) * PAGE:page * PAGE], 'total': len(items), 'page': page, 'pending': len(waiting)}


def propose(db, h, v):
    if v['source'] not in SOURCES:
        raise ValueError()
    found = current(db, v['source'], v['payment_id'])
    if not found:
        return None, 'Encaissement introuvable.'
    currency, balance = terms(db, v['source'], found['invoice'])
    corrected, shown = (crm.saas_money(v[k], currency) for k in ('corrected_amount', 'current_amount'))
    if shown != found['amount']:
        return None, 'Encaissement déjà corrigé ; actualisez.'
    if pending(db, v['source'], v['payment_id']):
        return None, 'Une correction est déjà en attente.'
    delta = corrected - found['amount']
    if not delta:
        return None, 'Le montant corrigé est identique.'
    if delta > balance:
        return None, 'Montant corrigé supérieur au solde de la créance.'
    rid = str(uuid.uuid4())
    db.execute('''INSERT INTO payment_correction_requests(id,source,payment_id,previous_amount,corrected_amount,delta,reason,evidence,actor_id,actor)
        VALUES(?,?,?,?,?,?,?,?,?,?)''', (rid, v['source'], v['payment_id'], str(found['amount']), str(corrected), str(delta),
                                          v['reason'], v['evidence'], h.actor_id, h.actor))
    return rid, 'CORRECTION_ENCAISSEMENT_PROPOSEE'


def decide(db, h, v):
    r = db.execute('SELECT source,payment_id,previous_amount,delta,actor_id FROM payment_correction_requests WHERE id=?', (v['request_id'],)).fetchone()
    if not r or r[4] == h.actor_id or db.execute('SELECT 1 FROM payment_correction_decisions WHERE request_id=?', (v['request_id'],)).fetchone():
        return None, 'Demande indisponible ou auto-validation interdite.'
    if v['decision'] == 'APPROUVE':
        found = current(db, r[0], r[1])
        if not found or found['amount'] != Decimal(r[2]):
            return None, 'Encaissement modifié ; nouvelle demande requise.'
        if Decimal(r[3]) > terms(db, r[0], found['invoice'])[1]:
            return None, 'Le solde de la créance ne couvre plus cette correction.'
    db.execute('INSERT INTO payment_correction_decisions(request_id,decision,reason,booked_on,actor_id,actor) VALUES(?,?,?,?,?,?)',
               (v['request_id'], v['decision'], v['reason'], date.today().isoformat(), h.actor_id, h.actor))
    return v['request_id'], 'CORRECTION_ENCAISSEMENT_' + v['decision']


def handle(h, connect, method):
    if not h.admin_authorized():
        return
    if method == 'GET':
        try:
            q = parse_qs(urlsplit(h.path).query)
            page, search, state = int(q.get('page', ['1'])[0]), text_search.fold(q.get('q', [''])[0]), q.get('state', [''])[0]
            if not 1 <= page <= 10000 or len(search) > 120 or state not in ('', 'PENDING', 'CORRECTED'):
                raise ValueError()
        except ValueError:
            return h.json_response(400, {'error': 'Filtre invalide.'})
        with connect() as db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN')
            return h.json_response(200, listing(db, h, search, state, page))
    if not h.actor_id or h.role not in ('ADMIN', 'COMPTABLE'):
        return h.json_response(403, {'error': 'Compte nominatif autorisé requis.'})
    try:
        size = int(h.headers.get('Content-Length', '0'))
        if not 0 < size <= 8000 or h.headers.get_content_type() != 'application/json':
            raise ValueError()
        v = json.loads(h.rfile.read(size))
        if not isinstance(v, dict) or any(not isinstance(x, str) or not x.strip() or len(x) > 500 or '\x00' in x for x in v.values()):
            raise ValueError()
        v = {k: x.strip() for k, x in v.items()}
        if set(v) == {'source', 'payment_id', 'current_amount', 'corrected_amount', 'reason', 'evidence'}:
            action = propose
        elif set(v) == {'request_id', 'decision', 'reason'} and v['decision'] in ('APPROUVE', 'REJETE'):
            if h.role != 'ADMIN':
                return h.json_response(403, {'error': 'Validation administrateur requise.'})
            action = decide
        else:
            raise ValueError()
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            rid, outcome = action(db, h, v)
            if not rid:
                return h.json_response(409, {'error': outcome})
            db.execute('INSERT INTO billing_events(entity_id,event) VALUES(?,?)', (rid, outcome))
        return h.json_response(201, {'id': rid})
    except (ValueError, TypeError, UnicodeError):
        return h.json_response(400, {'error': 'Champs invalides.'})
    except sqlite3.IntegrityError:
        return h.json_response(409, {'error': 'Demande déjà traitée.'})
