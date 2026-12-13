"""Mobile Money statements (V332): manual import, matching with open receivables, approval by another person.

The file is a generic DSIG layout filled in by a person from the operator's statement. It is not an official
Orange Money or MTN MoMo format, and nothing here connects to an operator: a line is a declaration to check.
Importing records no payment. Approving one line records one payment, under the same rule as manual entry.
Phone numbers are never stored: extra columns are refused, and an invoice reference is kept only when it exists.
"""
import csv
import hashlib
import io
import json
import re
import sqlite3
import uuid
from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import accounts
import billing
import credit_notes
import mobile_payment_reconciliation as matching

COLUMNS = ['reference', 'date', 'montant', 'devise', 'facture']
PROVIDERS = ('ORANGE_MONEY', 'MTN_MOMO', 'OTHER')
WRITERS = ('ADMIN', 'COMPTABLE')
MAX_LINES = 1000
MAX_BODY = 256 * 1024
PAGE = 25
PHONE = re.compile(r'(?:00224|224)?6[0-9]{8}')


class Refused(Exception):
    """An explanation for the person importing the file."""


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS mobile_payment_imports(
        id TEXT PRIMARY KEY, provider TEXT NOT NULL, sha256 TEXT NOT NULL, actor_id TEXT NOT NULL, actor TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(provider,sha256))''')
    db.execute('''CREATE TABLE IF NOT EXISTS mobile_payment_lines(
        id TEXT PRIMARY KEY, import_id TEXT NOT NULL REFERENCES mobile_payment_imports(id), line INTEGER NOT NULL,
        provider TEXT NOT NULL, reference TEXT NOT NULL COLLATE NOCASE, currency TEXT NOT NULL, amount TEXT NOT NULL, paid_date TEXT NOT NULL,
        invoice_id TEXT REFERENCES invoices(id), state TEXT NOT NULL, detail TEXT NOT NULL,
        payment_id TEXT UNIQUE REFERENCES payments(id), reviewer TEXT, reason TEXT, decided_at TEXT)''')
    # One operator transaction can be pending or recorded only once, whatever the number of statements.
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS mobile_payment_lines_active ON mobile_payment_lines(provider,reference)
        WHERE state IN ('A_VALIDER','ENREGISTRE')""")


def parse(provider, content):
    """Validated candidates [(line number, date, candidate)]; any invalid line refuses the whole file."""
    content = content.removeprefix('﻿')
    first = content.split('\n', 1)[0]
    try:
        rows = list(csv.reader(io.StringIO(content, newline=''), delimiter=';' if ';' in first else ',', strict=True))
    except csv.Error:
        raise Refused('Fichier CSV illisible.') from None
    if not rows or [x.strip().casefold() for x in rows[0]] != COLUMNS:
        raise Refused('En-tête attendu, sans autre colonne : ' + ';'.join(COLUMNS) + '.')
    found, today = [], date.today().isoformat()
    for number, row in enumerate(rows[1:], 2):
        if not any(x.strip() for x in row):
            continue
        if len(found) == MAX_LINES:
            raise Refused(f'{MAX_LINES} lignes maximum par fichier.')
        try:
            if len(row) != len(COLUMNS):
                raise ValueError()
            reference, day, amount, currency, invoice = (x.strip() for x in row)
            if PHONE.fullmatch(reference):
                raise Refused(f'Ligne {number} : la référence ressemble à un numéro de téléphone. Indiquez l’identifiant de transaction.')
            if date.fromisoformat(day).isoformat() != day or day > today:
                raise ValueError()
            candidate = dict(provider=provider, reference=reference, currency=currency, amount=amount, invoice_reference=invoice)
            matching.match_candidate(candidate, dict(currency=currency, reference='', balance='0'))
        except ValueError:
            raise Refused(f'Ligne {number} invalide : référence, date AAAA-MM-JJ passée, montant, devise et facture sont requis.') from None
        found.append((number, day, candidate))
    if not found:
        raise Refused('Aucune ligne à importer.')
    return found


def recorded(db, provider, reference):
    """The transaction is already a payment, entered by hand or through a statement."""
    names = (reference, provider + ':' + reference)
    return any(db.execute(f'SELECT 1 FROM {table} WHERE reference COLLATE NOCASE IN (?,?)', names).fetchone() for table in ('payments', 'saas_receipts'))


def receivables(db):
    return {reference: dict(id=ident, reference=reference, currency=currency, balance=credit_notes.balance(db, ident, amount))
            for ident, reference, currency, amount in db.execute('''SELECT i.id,i.reference,q.currency,i.amount FROM invoices i
                JOIN missions m ON m.id=i.mission_id JOIN quotes q ON q.id=m.quote_id''').fetchall()}


def classify(db, candidates):
    """(state, detail, invoice id) for each candidate; balances are consumed in file order."""
    known = receivables(db)
    used = {r[0].casefold() for r in db.execute("SELECT reference FROM mobile_payment_lines WHERE provider=? AND state IN ('A_VALIDER','ENREGISTRE')",
                                                (candidates[0]['provider'],))}
    seen, fresh, results = set(), [], []
    for c in candidates:
        name = c['reference'].casefold()
        duplicate = 'MEME_RELEVE' if name in seen else 'DEJA_IMPORTE' if name in used else 'DEJA_ENCAISSE' if recorded(db, c['provider'], c['reference']) else ''
        seen.add(name)
        results.append(('DOUBLON', duplicate) if duplicate else None)
        if not duplicate:
            fresh.append(c)
    wanted = {c['invoice_reference'] for c in fresh}
    batch = matching.reconcile_batch(fresh, [{k: str(r[k]) for k in ('currency', 'reference', 'balance')} for r in known.values()
                                             if r['reference'] in wanted and r['balance'] >= 0])
    statuses = iter(batch['items'])
    final = []
    for c, result in zip(candidates, results):
        invoice = known.get(c['invoice_reference'])
        if not result:
            if next(statuses)['status'] == 'REVIEW_REQUIRED':
                result = ('A_VALIDER', '')
            else:
                result = ('ECART', 'FACTURE_INCONNUE' if not invoice else 'DEVISE_DIFFERENTE' if invoice['currency'] != c['currency'] else 'SUPERIEUR_AU_SOLDE')
        final.append((*result, invoice['id'] if invoice else None))
    return final


def load(h, connect):
    size = int(h.headers.get('Content-Length', '0'))
    if size > MAX_BODY:
        raise Refused('Fichier trop volumineux (250 Kio maximum).')
    data = read(h, size)
    if set(data) != {'provider', 'content'} or data['provider'] not in PROVIDERS:
        raise ValueError()
    provider, digest = data['provider'], hashlib.sha256(data['content'].encode()).hexdigest()
    lines = parse(provider, data['content'])
    candidates = [c for _, _, c in lines]
    same = {}
    for number, day, c in lines:
        if same.setdefault(c['reference'].casefold(), (day, {**c, 'reference': ''})) != (day, {**c, 'reference': ''}):
            raise Refused(f'Ligne {number} : même référence de transaction avec des informations différentes.')
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        known = db.execute('SELECT id FROM mobile_payment_imports WHERE provider=? AND sha256=?', (provider, digest)).fetchone()
        ident = known[0] if known else str(uuid.uuid4())
        if not known:
            db.execute('INSERT INTO mobile_payment_imports(id,provider,sha256,actor_id,actor) VALUES(?,?,?,?,?)', (ident, provider, digest, h.actor_id, h.actor))
            for (number, day, c), (state, detail, invoice) in zip(lines, classify(db, candidates)):
                db.execute('''INSERT INTO mobile_payment_lines(id,import_id,line,provider,reference,currency,amount,paid_date,invoice_id,state,detail)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)''', (str(uuid.uuid4()), ident, number, provider, c['reference'], c['currency'], c['amount'], day, invoice, state, detail))
            accounts.event(db, h.actor, 'MOBILE_MONEY_IMPORTE', ident)
        counts = dict(db.execute('SELECT state,count(*) FROM mobile_payment_lines WHERE import_id=? GROUP BY state', (ident,)).fetchall())
    return h.json_response(200 if known else 201, {'id': ident, 'existing': bool(known), 'counts': counts})


def read(h, size, limit=MAX_BODY):
    if not 0 < size <= limit or h.headers.get_content_type() != 'application/json':
        raise ValueError()
    data = json.loads(h.rfile.read(size))
    if not isinstance(data, dict) or any(not isinstance(v, str) or '\x00' in v for v in data.values()):
        raise ValueError()
    return data


def decide(h, connect, ident):
    data = read(h, int(h.headers.get('Content-Length', '0')), 4000)
    if set(data) != {'decision', 'reason'} or data['decision'] not in ('APPROUVE', 'REJETE') or not 0 < len(data['reason'].strip()) <= 500:
        raise ValueError()
    refuse = lambda message: h.json_response(409, {'error': message})
    with connect() as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN IMMEDIATE')
        line = db.execute('''SELECT l.*,i.actor_id FROM mobile_payment_lines l JOIN mobile_payment_imports i ON i.id=l.import_id WHERE l.id=?''', (ident,)).fetchone()
        if not line:
            return h.json_response(404, {'error': 'Ligne introuvable.'})
        if line['state'] != 'A_VALIDER':
            return refuse('Cette ligne n’est pas en attente de validation.')
        if line['actor_id'] == h.actor_id:
            return refuse('La personne qui a importé le relevé ne peut pas décider ses lignes.')
        payment, state = None, 'REJETE'
        if data['decision'] == 'APPROUVE':
            invoice = db.execute('''SELECT i.id,i.amount,q.currency FROM invoices i JOIN missions m ON m.id=i.mission_id
                JOIN quotes q ON q.id=m.quote_id WHERE i.id=?''', (line['invoice_id'],)).fetchone()
            if not invoice or invoice['currency'] != line['currency']:
                return refuse('La créance ou sa devise a changé.')
            if recorded(db, line['provider'], line['reference']):
                return refuse('Cette transaction est déjà enregistrée comme encaissement.')
            amount = billing.amount(line['amount'], line['currency'])
            if amount > credit_notes.balance(db, invoice['id'], invoice['amount']):
                return refuse('Paiement supérieur au solde actuel de la créance.')
            payment, state = str(uuid.uuid4()), 'ENREGISTRE'
            db.execute('INSERT INTO payments(id,invoice_id,reference,amount,paid_date) VALUES(?,?,?,?,?)',
                       (payment, invoice['id'], line['provider'] + ':' + line['reference'], str(amount), line['paid_date']))
            db.execute("INSERT INTO billing_events(entity_id,event) VALUES(?,'PAIEMENT_ENREGISTRE')", (payment,))
        db.execute('UPDATE mobile_payment_lines SET state=?,payment_id=?,reviewer=?,reason=?,decided_at=CURRENT_TIMESTAMP WHERE id=?',
                   (state, payment, h.actor, data['reason'].strip(), ident))
        accounts.event(db, h.actor, 'MOBILE_MONEY_' + state, ident)
    return h.json_response(201, {'id': ident, 'state': state})


def listing(h, connect):
    query = parse_qs(urlsplit(h.path).query)
    page, state = int(query.get('page', ['1'])[0]), query.get('state', [''])[0]
    if not 1 <= page <= 10000 or state not in ('', 'A_VALIDER', 'ECART', 'DOUBLON', 'ENREGISTRE', 'REJETE'):
        raise ValueError()
    with connect() as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        where, args = (' WHERE l.state=?', (state,)) if state else ('', ())
        items = [dict(r) for r in db.execute('''SELECT l.id,l.line,l.provider,l.reference,l.currency,l.amount,l.paid_date,l.state,l.detail,l.reviewer,l.reason,
            l.decided_at,p.actor AS importer,p.actor_id,p.created_at,i.id AS invoice_id,i.reference AS invoice_reference,i.amount AS invoice_amount
            FROM mobile_payment_lines l JOIN mobile_payment_imports p ON p.id=l.import_id LEFT JOIN invoices i ON i.id=l.invoice_id''' + where +
            " ORDER BY l.state='A_VALIDER' DESC,p.rowid DESC,l.line LIMIT ? OFFSET ?", (*args, PAGE, (page - 1) * PAGE))]
        for item in items:
            importer, invoice, total = item.pop('actor_id'), item.pop('invoice_id'), item.pop('invoice_amount')
            balance = credit_notes.balance(db, invoice, total) if invoice else None
            item['balance'] = str(balance) if invoice else None
            item['partial'] = item['state'] == 'A_VALIDER' and Decimal(item['amount']) < balance
            item['can_decide'] = item['state'] == 'A_VALIDER' and bool(h.actor_id) and h.role in WRITERS and h.actor_id != importer
        count = db.execute('SELECT count(*) FROM mobile_payment_lines l' + where, args).fetchone()[0]
    return h.json_response(200, {'items': items, 'total': count, 'page': page, 'page_size': PAGE, 'can_write': bool(h.actor_id) and h.role in WRITERS})


def handle(h, connect, method, ident=None):
    if not h.admin_authorized():
        return
    if (h.headers.get('Origin') and h.headers['Origin'] != h.expected_origin()) or h.headers.get('Sec-Fetch-Site') == 'cross-site':
        return h.json_response(403, {'error': 'Origine interdite.'})
    if method == 'POST' and (not h.actor_id or h.role not in WRITERS):
        return h.json_response(403, {'error': 'Compte nominatif de la finance requis.'})
    try:
        if method == 'GET':
            return listing(h, connect)
        return decide(h, connect, ident) if ident else load(h, connect)
    except Refused as exc:
        return h.json_response(400, {'error': str(exc)})
    except (ValueError, TypeError, UnicodeError):
        return h.json_response(400, {'error': 'Champs invalides.'})
    except sqlite3.IntegrityError:
        return h.json_response(409, {'error': 'Transaction déjà importée ou encaissée.'})
