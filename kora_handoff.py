"""Receivables handoff to Kora Finance (V331): prepared, approved by another person, frozen and signed.

No network call exists here: the approved file is downloaded and carried by a person, so `transfer_executed`
stays false. Kora has no matching import yet; the receipt format below is DSIG's proposal. A receipt is
imported by hand and compared with the batch: it is evidence to review, not an authenticated answer.
"""
import hashlib
import hmac
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import accounts
import kora_export

DOMAIN = b'DSIG-KORA-HANDOFF-V1\n'
WRITERS = ('ADMIN', 'COMPTABLE')
PAGE = 10
MAX_RECEIPT = 2 * 1024 * 1024
MAX_GAPS = 200


class KeyUnavailable(Exception):
    pass


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS kora_batches(
        id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, export TEXT NOT NULL, items INTEGER NOT NULL,
        state TEXT NOT NULL DEFAULT 'PREPARE', author_id TEXT NOT NULL, author TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, reviewer TEXT, reason TEXT, decided_at TEXT, envelope TEXT)''')
    # The same receivables give the same batch; a refused one may be prepared again.
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS kora_batches_content ON kora_batches(sha256) WHERE state<>'REJETE'")
    db.execute('''CREATE TABLE IF NOT EXISTS kora_receipts(
        id TEXT PRIMARY KEY, batch_id TEXT NOT NULL REFERENCES kora_batches(id), sha256 TEXT NOT NULL,
        result TEXT NOT NULL, gaps TEXT NOT NULL, gap_count INTEGER NOT NULL, actor TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(batch_id,sha256))''')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def signing_key():
    """32 random bytes as 64 hexadecimal characters; there is no default and no fallback."""
    value = os.environ.get('DSIG_KORA_SIGNING_KEY', '')
    if not re.fullmatch(r'[0-9a-f]{64}', value) or len(set(value)) < 2:
        raise KeyUnavailable()
    return bytes.fromhex(value)


def key_id(key):
    return hmac.new(key, b'DSIG-KORA-KEY-ID', hashlib.sha256).hexdigest()[:16]


def sign(key, envelope):
    return hmac.new(key, DOMAIN + canonical(envelope).encode(), hashlib.sha256).hexdigest()


def intact(text):
    """The stored file still matches its digest and, when the key that signed it is in use, its signature."""
    envelope = json.loads(text)
    signature = envelope.pop('signature')
    kora_export.verify_export(envelope['export'])
    try:
        key = signing_key()
    except KeyUnavailable:
        return True
    return envelope['key_id'] != key_id(key) or hmac.compare_digest(signature, sign(key, envelope))


def body(h, limit):
    size = int(h.headers.get('Content-Length', '0'))
    if not 0 < size <= limit or h.headers.get_content_type() != 'application/json':
        raise ValueError()
    data = json.loads(h.rfile.read(size))
    if not isinstance(data, dict):
        raise ValueError()
    return data


def listing(h, connect):
    query = parse_qs(urlsplit(h.path).query)
    page = int(query.get('page', ['1'])[0])
    if not 1 <= page <= 10000:
        raise ValueError()
    with connect() as db:
        db.execute('BEGIN')
        problem = ''
        try:
            live = kora_export.export_receivables(db)['sha256']
        except ValueError:
            live, problem = None, 'Le registre des créances contient une valeur incohérente : aucun lot ne peut être préparé.'
        db.row_factory = sqlite3.Row
        items = [dict(r) for r in db.execute('''SELECT id,sha256,items,state,author_id,author,created_at,reviewer,reason,decided_at
            FROM kora_batches ORDER BY rowid DESC LIMIT ? OFFSET ?''', (PAGE, (page - 1) * PAGE))]
        for item in items:
            author = item.pop('author_id')
            item['current'] = item['sha256'] == live
            item['can_decide'] = item['state'] == 'PREPARE' and bool(h.actor_id) and h.role in WRITERS and h.actor_id != author
            item['transfer_executed'] = False
            item['receipts'] = [dict(r) | {'gaps': json.loads(r['gaps'])} for r in db.execute('''SELECT result,gaps,gap_count,actor,created_at
                FROM kora_receipts WHERE batch_id=? ORDER BY rowid DESC LIMIT 10''', (item['id'],))]
        total = db.execute('SELECT count(*) FROM kora_batches').fetchone()[0]
    try:
        ready = bool(signing_key())
    except KeyUnavailable:
        ready = False
    return h.json_response(200, {'items': items, 'total': total, 'page': page, 'page_size': PAGE, 'problem': problem, 'signing_ready': ready,
                                 'can_write': bool(h.actor_id) and h.role in WRITERS, 'transfer_executed': False})


def prepare(h, connect):
    if body(h, 1000) != {'action': 'PREPARER'}:
        raise ValueError()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            report = kora_export.export_receivables(db)
        except ValueError:
            return h.json_response(409, {'error': 'Le registre des créances contient une valeur incohérente. Aucun lot préparé.'})
        if not report['items']:
            return h.json_response(409, {'error': 'Aucune créance à préparer.'})
        known = db.execute("SELECT id,state FROM kora_batches WHERE sha256=? AND state<>'REJETE'", (report['sha256'],)).fetchone()
        if known:
            return h.json_response(200, {'id': known[0], 'state': known[1], 'existing': True})
        ident = str(uuid.uuid4())
        db.execute('INSERT INTO kora_batches(id,sha256,export,items,author_id,author) VALUES(?,?,?,?,?,?)',
                   (ident, report['sha256'], canonical(report), len(report['items']), h.actor_id, h.actor))
        accounts.event(db, h.actor, 'KORA_LOT_PREPARE', ident)
    return h.json_response(201, {'id': ident, 'state': 'PREPARE', 'existing': False})


def decide(h, connect, ident):
    data = body(h, 4000)
    if set(data) != {'decision', 'reason'} or data['decision'] not in ('APPROUVE', 'REJETE') or not isinstance(data['reason'], str) \
            or not 0 < len(data['reason'].strip()) <= 500 or '\x00' in data['reason']:
        raise ValueError()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        batch = db.execute('SELECT state,author_id,author,created_at,sha256,export FROM kora_batches WHERE id=?', (ident,)).fetchone()
        if not batch:
            return h.json_response(404, {'error': 'Lot introuvable.'})
        state, author_id, author, created, digest, export = batch
        if state != 'PREPARE':
            return h.json_response(409, {'error': 'Lot déjà traité. Actualisez.'})
        if author_id == h.actor_id:
            return h.json_response(409, {'error': 'La personne qui a préparé le lot ne peut pas le décider.'})
        envelope, now = None, datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        if data['decision'] == 'APPROUVE':
            report = json.loads(export)
            kora_export.verify_export(report)
            try:
                live = kora_export.export_receivables(db)['sha256']
            except ValueError:
                live = None
            if live != digest:
                return h.json_response(409, {'error': 'Les créances ont changé depuis la préparation. Rejetez ce lot et préparez-en un nouveau.'})
            try:
                key = signing_key()
            except KeyUnavailable:
                return h.json_response(503, {'error': 'Clé de signature Kora absente ou invalide : approbation impossible. Contactez l’exploitation.'})
            envelope = dict(envelope_version=1, correlation_id=ident, prepared_by=author, prepared_at=created, approved_by=h.actor, approved_at=now,
                            algorithm='HMAC-SHA256', key_id=key_id(key), export=report)
            envelope = canonical(envelope | {'signature': sign(key, envelope)})
        db.execute('UPDATE kora_batches SET state=?,reviewer=?,reason=?,decided_at=?,envelope=? WHERE id=?',
                   (data['decision'], h.actor, data['reason'].strip(), now, envelope, ident))
        accounts.event(db, h.actor, 'KORA_LOT_' + data['decision'], ident)
    return h.json_response(201, {'id': ident, 'state': data['decision']})


def download(h, connect, ident):
    if h.role not in WRITERS:
        return h.json_response(403, {'error': 'Téléchargement réservé à la finance.'})
    with connect() as db:
        row = db.execute('SELECT state,envelope FROM kora_batches WHERE id=?', (ident,)).fetchone()
        if not row:
            return h.json_response(404, {'error': 'Lot introuvable.'})
        if row[0] != 'APPROUVE':
            return h.json_response(409, {'error': 'Seul un lot approuvé peut être téléchargé.'})
        try:
            valid = intact(row[1])
        except (ValueError, TypeError, KeyError):
            valid = False
        if not valid:
            accounts.event(db, h.actor, 'KORA_LOT_ALTERE', ident)
            return h.json_response(409, {'error': 'Le fichier enregistré ne correspond plus à sa signature. Téléchargement refusé.'})
        accounts.event(db, h.actor, 'KORA_LOT_TELECHARGE', ident)
    data = row[1].encode()
    h.send_response(200)
    for name, value in (('Content-Type', 'application/json'), ('Content-Disposition', f'attachment; filename="dsig-kora-{ident}.json"'),
                        ('Cache-Control', 'no-store'), ('Content-Length', str(len(data)))):
        h.send_header(name, value)
    h.end_headers()
    h.wfile.write(data)


def receipt_rows(data, ident):
    """Rows of a receipt by source identifier; None when it answers another batch."""
    if set(data) != {'schema_version', 'source', 'correlation_id', 'sha256', 'items'} or type(data['schema_version']) is not int \
            or data['schema_version'] != 1 or data['source'] != 'KORA' or not isinstance(data['items'], list) \
            or not isinstance(data['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', data['sha256']) or not isinstance(data['correlation_id'], str):
        raise ValueError()
    if data['correlation_id'] != ident:
        return None
    rows = {}
    for row in data['items']:
        if not isinstance(row, dict) or set(row) != {'source_id', 'currency', 'amount', 'balance'} or any(not isinstance(v, str) for v in row.values()) \
                or str(uuid.UUID(row['source_id'])) != row['source_id'] or row['source_id'] in rows or not re.fullmatch(r'[A-Z]{3}', row['currency']) \
                or any(not re.fullmatch(r'[0-9]{1,20}(?:\.[0-9]{1,2})?', row[k]) for k in ('amount', 'balance')):
            raise ValueError()
        rows[row['source_id']] = row
    return rows


def compare(report, digest, rows):
    gaps = []
    if digest != report['sha256']:
        gaps.append({'kind': 'EMPREINTE', 'reference': '', 'expected': report['sha256'], 'received': digest})
    for sent in report['items']:
        got = rows.pop(sent['source_id'], None)
        if not got:
            gaps.append({'kind': 'MANQUANT', 'reference': sent['reference'], 'expected': sent['amount'] + ' ' + sent['currency'], 'received': ''})
            continue
        if got['currency'] != sent['currency']:
            gaps.append({'kind': 'DEVISE', 'reference': sent['reference'], 'expected': sent['currency'], 'received': got['currency']})
        for field, kind in (('amount', 'MONTANT'), ('balance', 'SOLDE')):
            if Decimal(got[field]) != Decimal(sent[field]):
                gaps.append({'kind': kind, 'reference': sent['reference'], 'expected': sent[field], 'received': got[field]})
    for ident, got in rows.items():
        gaps.append({'kind': 'INCONNU', 'reference': ident, 'expected': '', 'received': got['amount'] + ' ' + got['currency']})
    return gaps


def receive(h, connect, ident):
    data = body(h, MAX_RECEIPT)
    rows = receipt_rows(data, ident)
    if rows is None:
        return h.json_response(409, {'error': 'Cet accusé concerne un autre lot.'})
    digest = hashlib.sha256(canonical(data).encode()).hexdigest()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        batch = db.execute('SELECT state,export FROM kora_batches WHERE id=?', (ident,)).fetchone()
        if not batch:
            return h.json_response(404, {'error': 'Lot introuvable.'})
        if batch[0] != 'APPROUVE':
            return h.json_response(409, {'error': 'Un accusé ne peut être rapproché que d’un lot approuvé.'})
        known = db.execute('SELECT id,result,gaps,gap_count FROM kora_receipts WHERE batch_id=? AND sha256=?', (ident, digest)).fetchone()
        if known:
            return h.json_response(200, {'id': known[0], 'result': known[1], 'gaps': json.loads(known[2]), 'gap_count': known[3]})
        gaps = compare(json.loads(batch[1]), data['sha256'], rows)
        result, oid = 'ECARTS' if gaps else 'CONFORME', str(uuid.uuid4())
        db.execute('INSERT INTO kora_receipts(id,batch_id,sha256,result,gaps,gap_count,actor) VALUES(?,?,?,?,?,?,?)',
                   (oid, ident, digest, result, json.dumps(gaps[:MAX_GAPS], ensure_ascii=False), len(gaps), h.actor))
        accounts.event(db, h.actor, 'KORA_ACCUSE_' + result, ident)
    return h.json_response(201, {'id': oid, 'result': result, 'gaps': gaps[:MAX_GAPS], 'gap_count': len(gaps)})


def handle(h, connect, method, ident=None, action=None):
    if not h.admin_authorized():
        return
    if (h.headers.get('Origin') and h.headers['Origin'] != h.expected_origin()) or h.headers.get('Sec-Fetch-Site') == 'cross-site':
        return h.json_response(403, {'error': 'Origine interdite.'})
    if method == 'POST' and (not h.actor_id or h.role not in WRITERS):
        return h.json_response(403, {'error': 'Compte nominatif de la finance requis.'})
    try:
        if method == 'GET':
            return download(h, connect, ident) if ident else listing(h, connect)
        if not ident:
            return prepare(h, connect)
        return decide(h, connect, ident) if action == 'decision' else receive(h, connect, ident)
    except (ValueError, TypeError, UnicodeError):
        return h.json_response(400, {'error': 'Champs ou fichier invalides.'})
