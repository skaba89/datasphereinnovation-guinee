"""Internal SaaS price grid (V296): proposed by sales, validated by an administrator, never published.

A line is immutable: a price change is a new line, and the previous one is withdrawn. Two validated lines
cannot cover the same product, label, currency, cycle and day. The grid sends nothing and commits to nothing.
"""
import json
import re
import sqlite3
import uuid
from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import accounts

CURRENCIES = ('GNF', 'XOF', 'EUR', 'USD')
CYCLES = ('MONTHLY', 'ANNUAL')
PRICES = ('unit_price', 'setup', 'training')
FIELDS = ('product_id', 'label', 'currency', 'cycle', *PRICES, 'valid_from', 'valid_until')
TRANSITIONS = {'PROPOSEE': ('VALIDEE', 'REFUSEE'), 'VALIDEE': ('RETIREE',)}
PAGE = 20


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS price_grid(
        id TEXT PRIMARY KEY, product_id TEXT NOT NULL, label TEXT NOT NULL, currency TEXT NOT NULL, cycle TEXT NOT NULL,
        unit_price TEXT NOT NULL, setup TEXT NOT NULL, training TEXT NOT NULL, valid_from TEXT NOT NULL, valid_until TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'PROPOSEE', author TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute('''CREATE TABLE IF NOT EXISTS price_grid_events(
        id INTEGER PRIMARY KEY, line_id TEXT NOT NULL REFERENCES price_grid(id), state TEXT NOT NULL,
        actor TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute('CREATE INDEX IF NOT EXISTS price_grid_product ON price_grid(product_id,state)')


def body(h):
    size = int(h.headers.get('Content-Length', '0'))
    if not 0 < size <= 4000 or h.headers.get_content_type() != 'application/json':
        raise ValueError()
    data = json.loads(h.rfile.read(size))
    if not isinstance(data, dict) or any(not isinstance(v, str) or '\x00' in v for v in data.values()):
        raise ValueError()
    return {k: v.strip() for k, v in data.items()}


def validate(data, products):
    if set(data) != set(FIELDS) or data['product_id'] not in products or not 0 < len(data['label']) <= 80:
        raise ValueError()
    if data['currency'] not in CURRENCIES or data['cycle'] not in CYCLES:
        raise ValueError()
    decimals = 0 if data['currency'] in ('GNF', 'XOF') else 2
    for key in PRICES:
        if not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?', data[key]):
            raise ValueError()
        value = Decimal(data[key])
        if value != round(value, decimals) or (key == 'unit_price' and value <= 0):
            raise ValueError()
        data[key] = f'{value:.{decimals}f}'
    for key in ('valid_from', 'valid_until'):
        if date.fromisoformat(data[key]).isoformat() != data[key]:
            raise ValueError()
    if data['valid_until'] < max(data['valid_from'], date.today().isoformat()):
        raise ValueError()
    return data


def check(db, inputs, today):
    """How a draft offer compares with the validated grid: information for the person who validates it."""
    lines = [dict(zip(('label', *PRICES), tuple(r))) for r in db.execute('''SELECT label,unit_price,setup,training FROM price_grid
        WHERE state='VALIDEE' AND product_id=? AND currency=? AND cycle=? AND valid_from<=? AND valid_until>=? ORDER BY label,id''',
                                                                       (inputs['product_id'], inputs['currency'], inputs['cycle'], today, today))]
    if not lines:
        return {'status': 'HORS_GRILLE'}

    def gap(line):
        return [abs(Decimal(line[k]) - Decimal(inputs[k])) for k in PRICES]
    nearest = min(lines, key=gap)
    return {'status': 'ECART' if any(gap(nearest)) else 'CONFORME', 'line': nearest}


def listing(h, connect, products):
    query = parse_qs(urlsplit(h.path).query, keep_blank_values=True)
    page = query.get('page', ['1'])[0]
    if set(query) - {'page'} or len(query.get('page', ['1'])) != 1 or not re.fullmatch(r'[1-9][0-9]{0,3}', page):
        raise ValueError()
    page, today = int(page), date.today().isoformat()
    with connect() as db:
        db.row_factory = sqlite3.Row
        total = db.execute('SELECT count(*) FROM price_grid').fetchone()[0]
        items = [dict(r) for r in db.execute("""SELECT * FROM price_grid ORDER BY CASE state WHEN 'PROPOSEE' THEN 0 WHEN 'VALIDEE' THEN 1 ELSE 2 END,
            product_id,label COLLATE NOCASE,valid_from DESC,id LIMIT ? OFFSET ?""", (PAGE, (page - 1) * PAGE))]
        for item in items:
            item['product'] = products.get(item['product_id'], item['product_id'])
            item['usable'] = item['state'] == 'VALIDEE' and item['valid_from'] <= today <= item['valid_until']
            item['actions'] = list(TRANSITIONS.get(item['state'], ())) if h.role == 'ADMIN' else []
            item['history'] = [dict(r) for r in db.execute(
                'SELECT state,actor,reason,created_at FROM price_grid_events WHERE line_id=? ORDER BY id', (item['id'],))]
    return h.json_response(200, {'items': items, 'total': total, 'page': page, 'page_size': PAGE, 'can_propose': h.role in ('ADMIN', 'COMMERCIAL')})


def propose(h, connect, products):
    values, ident = validate(body(h), products), str(uuid.uuid4())
    with connect() as db:
        db.execute(f"INSERT INTO price_grid(id,{','.join(FIELDS)},author) VALUES({','.join('?' * (len(FIELDS) + 2))})",
                   (ident, *(values[k] for k in FIELDS), h.actor))
        db.execute("INSERT INTO price_grid_events(line_id,state,actor,reason) VALUES(?,'PROPOSEE',?,'')", (ident, h.actor))
        accounts.event(db, h.actor, 'TARIF_PROPOSE', ident)
    return h.json_response(201, {'id': ident, 'state': 'PROPOSEE'})


def decide(h, connect, ident):
    data = body(h)
    if set(data) != {'state', 'action', 'reason'} or not 0 < len(data['reason']) <= 500:
        raise ValueError()
    with connect() as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN IMMEDIATE')
        line = db.execute('SELECT * FROM price_grid WHERE id=?', (ident,)).fetchone()
        if not line:
            return h.json_response(404, {'error': 'Tarif introuvable.'})
        if line['state'] != data['state'] or data['action'] not in TRANSITIONS.get(line['state'], ()):
            return h.json_response(409, {'error': 'Le tarif a changé. Actualisez la grille.'})
        if data['action'] == 'VALIDEE':
            if line['valid_until'] < date.today().isoformat():
                return h.json_response(409, {'error': 'La période de ce tarif est terminée.'})
            if db.execute("""SELECT 1 FROM price_grid WHERE state='VALIDEE' AND product_id=? AND label=? COLLATE NOCASE AND currency=? AND cycle=?
                    AND valid_from<=? AND valid_until>=?""", (line['product_id'], line['label'], line['currency'], line['cycle'],
                                                              line['valid_until'], line['valid_from'])).fetchone():
                return h.json_response(409, {'error': 'Un tarif validé couvre déjà cette période. Retirez-le d’abord.'})
        db.execute('UPDATE price_grid SET state=? WHERE id=?', (data['action'], ident))
        db.execute('INSERT INTO price_grid_events(line_id,state,actor,reason) VALUES(?,?,?,?)', (ident, data['action'], h.actor, data['reason']))
        accounts.event(db, h.actor, 'TARIF_' + data['action'], ident)
    return h.json_response(200, {'id': ident, 'state': data['action']})


def handle(h, connect, method, ident=None):
    if not h.admin_authorized():
        return
    if ident and h.role != 'ADMIN':
        return h.json_response(403, {'error': 'Décision réservée aux administrateurs.'})
    import crm
    products = {p['id']: p['name'] for p in crm.CATALOGUE}
    try:
        if ident:
            return decide(h, connect, ident)
        return listing(h, connect, products) if method == 'GET' else propose(h, connect, products)
    except (ValueError, TypeError):
        return h.json_response(400, {'error': 'Tarif invalide.'})
