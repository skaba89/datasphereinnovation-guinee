"""Client support: conversation, internal notes, states, deadlines, reopening and satisfaction (V334).

`customer_tickets` keeps the ticket itself; everything added here lives in new tables, so earlier tickets stay
readable as they are. Messages, notes and history are only ever inserted.

Two kinds of text never meet: what the client may read is in `support_messages`, what is internal is in
`support_notes` and `support_events`. The `portal_*` functions are the only ones called for a client, and their
queries do not name an internal text. Nothing here sends an e-mail.
"""
import json
import os
import re
import sqlite3
import uuid
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

import accounts
import text_search

PRIORITIES = ('CRITIQUE', 'HAUTE', 'NORMALE', 'BASSE')
CATEGORIES = ('INCIDENT', 'ACCES', 'QUESTION', 'EVOLUTION', 'FACTURATION', 'AUTRE')
# Moves chosen by the team. RESOLU is reached by resolving, OUVERT again by reopening: both need a text.
MOVES = {'OUVERT': ('EN_COURS', 'ATTENTE_CLIENT'), 'EN_COURS': ('ATTENTE_CLIENT',), 'ATTENTE_CLIENT': ('EN_COURS',), 'RESOLU': ()}
STATES = tuple(MOVES)
# Calendar days for CRITIQUE, HAUTE, NORMALE, BASSE: an internal proposal, not a contractual commitment.
DEFAULT_DAYS = '1,3,7,14'
MAX_CLIENT_MESSAGES = 200
MESSAGE_LIMIT, REASON_LIMIT = 4000, 1000
PAGE_SIZE = 10
CHANGED = 'Ticket modifié entre-temps : actualisez avant de recommencer.'


class Refused(Exception):
    """An explicit answer to the caller; the transaction is rolled back."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def schema(db):
    """Needs customer_tickets (crm) and client_portal_tickets (client_portal)."""
    db.execute('''CREATE TABLE IF NOT EXISTS support_tickets (
        ticket_id TEXT PRIMARY KEY REFERENCES customer_tickets(id), category TEXT NOT NULL DEFAULT 'AUTRE',
        assignee_id TEXT NOT NULL DEFAULT '', due_source TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS support_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id TEXT NOT NULL REFERENCES client_portal_tickets(ticket_id),
        side TEXT NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute('CREATE INDEX IF NOT EXISTS support_messages_ticket ON support_messages(ticket_id,id)')
    db.execute('''CREATE TABLE IF NOT EXISTS support_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id TEXT NOT NULL REFERENCES customer_tickets(id),
        author TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute('CREATE INDEX IF NOT EXISTS support_notes_ticket ON support_notes(ticket_id,id)')
    db.execute('''CREATE TABLE IF NOT EXISTS support_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id TEXT NOT NULL REFERENCES customer_tickets(id),
        side TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute('CREATE INDEX IF NOT EXISTS support_events_ticket ON support_events(ticket_id,action,id)')
    # One answer per resolution: cycle is the number of times the ticket was reopened before it.
    db.execute('''CREATE TABLE IF NOT EXISTS support_ratings (
        ticket_id TEXT NOT NULL REFERENCES client_portal_tickets(ticket_id), cycle INTEGER NOT NULL, csat INTEGER NOT NULL,
        comment TEXT NOT NULL, account_id TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(ticket_id,cycle))''')


def delays():
    """Days per priority. Called at start-up: an invalid value stops the server."""
    raw = os.environ.get('DSIG_SUPPORT_DAYS', '') or DEFAULT_DAYS
    days = [int(x) for x in raw.split(',')] if re.fullmatch(r'[1-9][0-9]?(?:,[1-9][0-9]?){3}', raw) else []
    if not days or days != sorted(days) or days[-1] > 90:
        raise ValueError('DSIG_SUPPORT_DAYS : quatre nombres de jours croissants de 1 à 90 attendus '
                         '(critique,haute,normale,basse), par exemple ' + DEFAULT_DAYS + '.')
    return dict(zip(PRIORITIES, days))


def deadline(priority, start):
    return (date.fromisoformat(start) + timedelta(days=delays()[priority])).isoformat()


def text(data, key, limit, required=True):
    value = data[key]
    if not isinstance(value, str) or len(value) > limit or '\x00' in value or required and not value.strip():
        raise ValueError()
    return value.strip()


def body_of(h):
    """JSON object of a request; ValueError otherwise."""
    size = int(h.headers.get('Content-Length', '0'))
    # 4 000 characters, up to four bytes each, plus the JSON around them.
    if not 0 < size <= 20000 or h.headers.get_content_type() != 'application/json':
        raise ValueError()
    data = json.loads(h.rfile.read(size))
    if not isinstance(data, dict):
        raise ValueError()
    return data


def keys(data, *names):
    if set(data) != set(names) or 'version' in names and (type(data['version']) is not int or data['version'] < 1):
        raise ValueError()


def _event(db, ticket, side, actor, action, detail=''):
    db.execute('INSERT INTO support_events(ticket_id,side,actor,action,detail) VALUES(?,?,?,?,?)', (ticket, side, actor, action, detail))


def _message(db, ticket, side, author, body):
    db.execute('INSERT INTO support_messages(ticket_id,side,author,body) VALUES(?,?,?,?)', (ticket, side, author, body))


def _cycle(db, ticket):
    return db.execute("SELECT count(*) FROM support_events WHERE ticket_id=? AND action='ROUVERT'", (ticket,)).fetchone()[0]


def create(db, organization, title, priority, actor, *, side='EQUIPE', due=None, category='AUTRE', request=None):
    """Open a ticket. `request` is (account id, text) when it comes from the client portal."""
    ident, today = str(uuid.uuid4()), date.today().isoformat()
    db.execute('INSERT INTO customer_tickets(id,organization_id,title,priority,due_on,status,opened_on,actor) VALUES(?,?,?,?,?,?,?,?)',
               (ident, organization, title, priority, due or deadline(priority, today), 'OUVERT', today, actor))
    if request:
        db.execute('INSERT INTO client_portal_tickets VALUES(?,?,?)', (ident, *request))
    db.execute('INSERT INTO support_tickets(ticket_id,category,due_source) VALUES(?,?,?)', (ident, category, 'CONVENUE' if due else 'CALCULEE'))
    _event(db, ident, side, actor, 'OUVERT')
    accounts.event(db, actor, 'DEMANDE_CLIENT_CREEE' if request else 'TICKET_CLIENT_OUVERT', ident)
    return ident


def _reopen(db, ticket, side, actor, reason, priority, resolution, closed_on):
    """Back to OUVERT with a new deadline. The earlier resolution stays in the history."""
    if not db.execute("SELECT 1 FROM support_events WHERE ticket_id=? AND action='RESOLU'", (ticket,)).fetchone():
        # Resolved before this version: keep its note before a later resolution replaces it.
        db.execute("INSERT INTO support_events(ticket_id,side,actor,action,detail,created_at) VALUES(?,'EQUIPE','','RESOLU',?,?)", (ticket, resolution, closed_on))
    _event(db, ticket, side, actor, 'ROUVERT', reason)
    db.execute("UPDATE customer_tickets SET status='OUVERT',closed_on=NULL,due_on=?,version=version+1 WHERE id=?",
               (deadline(priority, date.today().isoformat()), ticket))
    db.execute("INSERT INTO support_tickets(ticket_id,due_source) VALUES(?,'CALCULEE') ON CONFLICT(ticket_id) DO UPDATE SET due_source='CALCULEE'", (ticket,))
    accounts.event(db, actor, 'TICKET_CLIENT_ROUVERT', ticket)


# ---- What a client may read and do ----

def _portal_ticket(db, organization, ticket):
    """The client's own request. Unknown, internal and foreign tickets get the same answer."""
    row = db.execute('''SELECT t.id,t.title,t.status,t.opened_on,t.closed_on,t.version,p.request_text
        FROM customer_tickets t JOIN client_portal_tickets p ON p.ticket_id=t.id
        WHERE t.id=? AND t.organization_id=?''', (ticket, organization)).fetchone()
    if not row:
        raise Refused(404, 'Demande introuvable.')
    return dict(row)


def portal_thread(db, organization, ticket):
    item = _portal_ticket(db, organization, ticket)
    messages = [{'side': 'CLIENT', 'body': item.pop('request_text'), 'created_at': item['opened_on']}]
    messages += [dict(r) for r in db.execute("""SELECT 'EQUIPE' AS side,reply AS body,created_at FROM client_ticket_replies WHERE ticket_id=?""", (ticket,))]
    messages += [dict(r) for r in db.execute('SELECT side,body,created_at FROM support_messages WHERE ticket_id=? ORDER BY id', (ticket,))]
    rating = db.execute('SELECT csat FROM support_ratings WHERE ticket_id=? AND cycle=?', (ticket, _cycle(db, ticket))).fetchone()
    resolved = item['status'] == 'RESOLU'
    return item | {'messages': messages, 'rating': rating[0] if rating and resolved else None,
                   'can_write': not resolved, 'can_reopen': resolved, 'can_rate': resolved and not rating}


def portal_act(db, organization, ticket, action, data, actor, actor_id):
    """One client action on one of the organisation's own requests. `data` is None when the body was unreadable."""
    item = _portal_ticket(db, organization, ticket)
    if data is None:
        raise ValueError()
    resolved = item['status'] == 'RESOLU'
    if action == 'messages':
        keys(data, 'body')
        body = text(data, 'body', MESSAGE_LIMIT)
        if resolved:
            raise Refused(409, 'Cette demande est résolue : rouvrez-la pour écrire.')
        if db.execute("SELECT count(*) FROM support_messages WHERE ticket_id=? AND side='CLIENT'", (ticket,)).fetchone()[0] >= MAX_CLIENT_MESSAGES:
            raise Refused(409, 'Nombre maximal de messages atteint : ouvrez une nouvelle demande.')
        _message(db, ticket, 'CLIENT', actor, body)
        status = 'EN_COURS' if item['status'] == 'ATTENTE_CLIENT' else item['status']
        if status != item['status']:
            _event(db, ticket, 'CLIENT', actor, 'ETAT', item['status'] + ' → ' + status)
        # The version moves with each client message: nobody resolves a ticket without having seen it.
        db.execute('UPDATE customer_tickets SET status=?,version=version+1 WHERE id=?', (status, ticket))
        accounts.event(db, actor, 'TICKET_MESSAGE_CLIENT', ticket)
        return
    if action == 'reopen':
        keys(data, 'version', 'reason')
        reason = text(data, 'reason', REASON_LIMIT)
        if not resolved:
            raise Refused(409, 'Cette demande est déjà ouverte.')
    else:
        keys(data, 'version', 'csat', 'comment')
        comment = text(data, 'comment', REASON_LIMIT, required=False)
        if type(data['csat']) is not int or not 1 <= data['csat'] <= 5:
            raise ValueError()
        cycle = _cycle(db, ticket)
        if not resolved or db.execute('SELECT 1 FROM support_ratings WHERE ticket_id=? AND cycle=?', (ticket, cycle)).fetchone():
            raise Refused(409, 'Un seul avis est possible, après la résolution de la demande.')
    if data['version'] != item['version']:
        raise Refused(409, CHANGED)
    if action == 'reopen':
        _message(db, ticket, 'CLIENT', actor, reason)
        _reopen(db, ticket, 'CLIENT', actor, reason,
                *db.execute('SELECT priority,resolution,closed_on FROM customer_tickets WHERE id=?', (ticket,)).fetchone())
        return
    db.execute('INSERT INTO support_ratings(ticket_id,cycle,csat,comment,account_id) VALUES(?,?,?,?,?)', (ticket, cycle, data['csat'], comment, actor_id))
    # The indicators read one score per ticket here: the client's last answer replaces the previous one.
    db.execute('UPDATE customer_tickets SET csat=?,version=version+1 WHERE id=?', (data['csat'], ticket))
    _event(db, ticket, 'CLIENT', actor, 'EVALUE', f"{data['csat']}/5")
    accounts.event(db, actor, 'TICKET_EVALUE_CLIENT', ticket)


# ---- Team ----

TICKETS = '''SELECT t.*,o.name AS company,p.request_text,COALESCE(s.category,'AUTRE') AS category,COALESCE(s.assignee_id,'') AS assignee_id,
    COALESCE(a.username,'') AS assignee,COALESCE(a.enabled,0) AS assignee_active,
    COALESCE(s.due_source,CASE WHEN p.ticket_id IS NULL THEN 'CONVENUE' ELSE 'CALCULEE' END) AS due_source,
    COALESCE((SELECT m.body FROM support_messages m WHERE m.ticket_id=t.id AND m.side='EQUIPE' ORDER BY m.id DESC LIMIT 1),r.reply) AS client_reply,
    (SELECT m.side FROM support_messages m WHERE m.ticket_id=t.id ORDER BY m.id DESC LIMIT 1) AS last_side
    FROM customer_tickets t JOIN organizations o ON o.id=t.organization_id
    LEFT JOIN client_portal_tickets p ON p.ticket_id=t.id LEFT JOIN client_ticket_replies r ON r.ticket_id=t.id
    LEFT JOIN support_tickets s ON s.ticket_id=t.id LEFT JOIN accounts a ON a.id=s.assignee_id'''


def _complete(row, today):
    item = dict(row)
    item['overdue'] = item['status'] != 'RESOLU' and item['due_on'] < today
    item['sla_met'] = item['closed_on'] <= item['due_on'] if item['closed_on'] else None
    item['assignee_active'] = bool(item['assignee_active'])
    item['awaiting_team'] = item['status'] != 'RESOLU' and item.pop('last_side') == 'CLIENT'
    return item


def assignees(db):
    """Enabled accounts whose role may write in the CRM."""
    roles = [r for r in accounts.ROLES if accounts.allowed(r, 'crm', 'POST')]
    return [dict(r) for r in db.execute(f"SELECT id,username FROM accounts WHERE enabled=1 AND role IN ({','.join('?' * len(roles))}) ORDER BY username", roles)]


def indicators(rows):
    """Per account and per priority. Internal date-based indicators, not a contractual guarantee."""
    groups = {}
    for r in rows:
        g = groups.setdefault(r['organization_id'], {'company': r['company'], 'open': 0, 'overdue': 0, 'resolved': 0, 'sla_met': 0, 'csat': [], 'nps': []})
        g['open'] += r['status'] != 'RESOLU'
        g['overdue'] += r['overdue']
        g['resolved'] += r['status'] == 'RESOLU'
        g['sla_met'] += r['sla_met'] is True
        for k in ('csat', 'nps'):
            if r[k] is not None:
                g[k].append(r[k])
    for g in groups.values():
        c, n = g.pop('csat'), g.pop('nps')
        g.update(csat_count=len(c), nps_count=len(n), csat_pct=round(sum(v >= 4 for v in c) * 100 / len(c), 1) if c else None,
                 nps_score=round((sum(v >= 9 for v in n) - sum(v <= 6 for v in n)) * 100 / len(n), 1) if n else None,
                 risk=g['overdue'] > 0 or any(v <= 2 for v in c))
    sla = {}
    for priority in reversed(PRIORITIES):
        tickets = [r for r in rows if r['priority'] == priority]
        resolved = [r for r in tickets if r['status'] == 'RESOLU']
        met = sum(r['sla_met'] is True for r in resolved)
        sla[priority] = {'open': len(tickets) - len(resolved), 'overdue': sum(r['overdue'] for r in tickets), 'resolved': len(resolved),
                         'met': met, 'attainment_pct': round(100 * met / len(resolved), 1) if resolved else None}
    return list(groups.values()), sla


def _listing(h, connect):
    query = parse_qs(urlsplit(h.path).query, keep_blank_values=True)
    page, q, status, mine = (query.get(k, [d])[0] for k, d in (('page', '1'), ('q', ''), ('status', ''), ('mine', '')))
    page = int(page)
    if set(query) - {'page', 'q', 'status', 'mine'} or not 1 <= page <= 10000 or status not in ('', 'ACTIF', 'RETARD', *STATES) or mine not in ('', '1'):
        raise ValueError()
    q, today = text_search.fold(q[:120]), date.today().isoformat()
    with connect() as db:
        db.row_factory = sqlite3.Row
        rows = [_complete(r, today) for r in db.execute(TICKETS + ' ORDER BY t.opened_on DESC,t.id')]
    groups, sla = indicators(rows)
    common = {'accounts': groups, 'as_of': today, 'sla_by_priority': sla}
    if urlsplit(h.path).path.startswith('/api/admin/direction/'):
        return common | {'total': len(rows)}
    selected = [r for r in rows if q in text_search.fold(r['company'] + ' ' + r['title']) and (not mine or r['assignee_id'] == (h.actor_id or '-'))
                and (status in ('', r['status']) or status == 'RETARD' and r['overdue'] or status == 'ACTIF' and r['status'] != 'RESOLU')]
    # Work first, the earliest deadline on top; resolved tickets after, the latest first.
    selected.sort(key=lambda r: (r['status'] == 'RESOLU', '' if r['status'] == 'RESOLU' else r['due_on']))
    return common | {'items': selected[(page - 1) * PAGE_SIZE:page * PAGE_SIZE], 'total': len(selected), 'page': page, 'page_size': PAGE_SIZE,
                     'delays': delays(), 'can_write': accounts.allowed(h.role, 'crm', 'POST')}


def _detail(h, connect, ticket):
    with connect() as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        row = db.execute(TICKETS + ' WHERE t.id=?', (ticket,)).fetchone()
        if not row:
            raise Refused(404, 'Ticket introuvable.')
        item = _complete(row, date.today().isoformat())

        def rows(sql):
            return [dict(r) for r in db.execute(sql, (ticket,))]
        messages = rows('''SELECT 'CLIENT' AS side,COALESCE(a.username,'') AS author,p.request_text AS body,t.opened_on AS created_at
            FROM client_portal_tickets p JOIN customer_tickets t ON t.id=p.ticket_id LEFT JOIN accounts a ON a.id=p.account_id WHERE p.ticket_id=?''')
        messages += rows("SELECT 'EQUIPE' AS side,actor AS author,reply AS body,created_at FROM client_ticket_replies WHERE ticket_id=?")
        messages += rows('SELECT side,author,body,created_at FROM support_messages WHERE ticket_id=? ORDER BY id')
        can_write = accounts.allowed(h.role, 'crm', 'POST')
        return {'ticket': item, 'messages': messages, 'can_write': can_write, 'moves': MOVES[item['status']],
                'notes': rows('SELECT author,body,created_at FROM support_notes WHERE ticket_id=? ORDER BY id'),
                'history': rows('SELECT side,actor,action,detail,created_at FROM support_events WHERE ticket_id=? ORDER BY id'),
                'ratings': rows('SELECT csat,comment,created_at FROM support_ratings WHERE ticket_id=? ORDER BY cycle'),
                'assignees': assignees(db) if can_write else []}


def _open_by_team(db, data, actor):
    keys(data, *({'organization_id', 'title', 'priority'} | set(data) & {'due_on', 'category'}))
    organization, title, category = text(data, 'organization_id', 36), text(data, 'title', 180), data.get('category', 'AUTRE')
    due = text(data, 'due_on', 10) if 'due_on' in data else None
    if str(uuid.UUID(organization)) != organization or data['priority'] not in PRIORITIES or category not in CATEGORIES:
        raise ValueError()
    if due and (date.fromisoformat(due).isoformat() != due or due < date.today().isoformat()):
        raise ValueError()
    if not db.execute("SELECT 1 FROM organizations WHERE id=? AND kind='CLIENT'", (organization,)).fetchone():
        raise Refused(409, 'Organisation cliente requise.')
    return create(db, organization, title, data['priority'], actor, due=due, category=category)


def _update(db, item, data, actor):
    """Status, assignment, category or priority; each real change is one line of history."""
    changes = {k: v for k, v in data.items() if k != 'version'}
    keys(data, 'version', *changes)
    if not changes or set(changes) - {'status', 'assignee_id', 'category', 'priority'} or not all(isinstance(v, str) for v in changes.values()):
        raise ValueError()
    if changes.get('status', 'OUVERT') not in STATES or changes.get('category', 'AUTRE') not in CATEGORIES or changes.get('priority', 'BASSE') not in PRIORITIES:
        raise ValueError()
    names = {'': 'personne'} | {x['id']: x['username'] for x in assignees(db)}
    if changes.get('assignee_id', '') not in names:
        raise ValueError()
    _current(item, data)
    if item['status'] == 'RESOLU':
        raise Refused(409, 'Ticket résolu : rouvrez-le avant de le modifier.')
    status = changes.get('status')
    if status and status not in MOVES[item['status']]:
        raise Refused(409, 'Changement d’état impossible.')
    changes = {k: v for k, v in changes.items() if item[k] != v}
    if not changes:
        return
    merged = item | changes
    if 'priority' in changes and item['due_source'] == 'CALCULEE':
        reopened = db.execute("SELECT date(max(created_at)) FROM support_events WHERE ticket_id=? AND action='ROUVERT'", (item['id'],)).fetchone()[0]
        merged['due_on'] = deadline(merged['priority'], reopened or item['opened_on'])
    db.execute('UPDATE customer_tickets SET status=?,priority=?,due_on=?,version=version+1 WHERE id=?',
               (merged['status'], merged['priority'], merged['due_on'], item['id']))
    db.execute('''INSERT INTO support_tickets(ticket_id,category,assignee_id,due_source) VALUES(?,?,?,?)
        ON CONFLICT(ticket_id) DO UPDATE SET category=excluded.category,assignee_id=excluded.assignee_id''',
               (item['id'], merged['category'], merged['assignee_id'], item['due_source']))
    for field, action in (('status', 'ETAT'), ('assignee_id', 'AFFECTATION'), ('category', 'CATEGORIE'), ('priority', 'PRIORITE')):
        if field in changes:
            before, after = (item['assignee'] or 'personne', names[changes[field]]) if field == 'assignee_id' else (item[field], changes[field])
            _event(db, item['id'], 'EQUIPE', actor, action, f'{before} → {after}')
            accounts.event(db, actor, 'TICKET_' + action, item['id'])


def _current(item, data):
    if data['version'] != item['version']:
        raise Refused(409, CHANGED)


def _act(db, item, action, data, actor):
    ticket, resolved, portal = item['id'], item['status'] == 'RESOLU', item['request_text'] is not None
    if action is None:
        return _update(db, item, data, actor)
    if action == 'notes':
        keys(data, 'body')
        db.execute('INSERT INTO support_notes(ticket_id,author,body) VALUES(?,?,?)', (ticket, actor, text(data, 'body', MESSAGE_LIMIT)))
        return accounts.event(db, actor, 'TICKET_NOTE_INTERNE', ticket)
    if action == 'messages':
        keys(data, 'version', 'body', 'wait')
        body = text(data, 'body', MESSAGE_LIMIT)
        if type(data['wait']) is not bool:
            raise ValueError()
        _current(item, data)
        if not portal:
            raise Refused(409, 'Ce ticket ne vient pas de l’espace client.')
        if resolved:
            raise Refused(409, 'Ticket résolu : rouvrez-le pour répondre.')
        _message(db, ticket, 'EQUIPE', actor, body)
        status = 'ATTENTE_CLIENT' if data['wait'] else 'EN_COURS'
        if status != item['status']:
            _event(db, ticket, 'EQUIPE', actor, 'ETAT', item['status'] + ' → ' + status)
        db.execute('UPDATE customer_tickets SET status=?,version=version+1 WHERE id=?', (status, ticket))
        return accounts.event(db, actor, 'TICKET_REPONSE_CLIENT', ticket)
    if action == 'reopen':
        keys(data, 'version', 'reason')
        reason = text(data, 'reason', REASON_LIMIT)
        _current(item, data)
        if not resolved:
            raise Refused(409, 'Ce ticket est déjà ouvert.')
        return _reopen(db, ticket, 'EQUIPE', actor, reason, item['priority'], item['resolution'], item['closed_on'])
    keys(data, 'version', 'resolution', 'csat', 'nps', 'feedback_note', *set(data) & {'client_reply'})
    resolution, feedback = text(data, 'resolution', REASON_LIMIT), text(data, 'feedback_note', REASON_LIMIT, required=False)
    reply = text(data, 'client_reply', REASON_LIMIT) if 'client_reply' in data else ''
    for k, low, high in (('csat', 1, 5), ('nps', 0, 10)):
        if data[k] is not None and (type(data[k]) is not int or not low <= data[k] <= high):
            raise ValueError()
    if resolved or data['version'] != item['version']:
        raise Refused(409, 'Ticket déjà résolu ou version obsolète.')
    if reply and not portal:
        raise Refused(409, 'Ce ticket ne vient pas de l’espace client.')
    if portal and (data['csat'] is not None or data['nps'] is not None):
        raise Refused(409, 'Le client donne lui-même son avis dans son espace.')
    if reply:
        _message(db, ticket, 'EQUIPE', actor, reply)
        accounts.event(db, actor, 'TICKET_REPONSE_CLIENT', ticket)
    # A score already given stays until a newer one: the ticket counts once in the indicators.
    db.execute('''UPDATE customer_tickets SET status='RESOLU',closed_on=?,resolution=?,csat=COALESCE(?,csat),nps=COALESCE(?,nps),
        feedback_note=?,version=version+1 WHERE id=?''', (date.today().isoformat(), resolution, data['csat'], data['nps'], feedback, ticket))
    _event(db, ticket, 'EQUIPE', actor, 'RESOLU', resolution + (' · Retour du client : ' + feedback if feedback else ''))
    accounts.event(db, actor, 'TICKET_CLIENT_RESOLU', ticket)


def handle(h, connect, method, ticket=None, action=None):
    if not h.admin_authorized():
        return
    try:
        if method == 'GET':
            return h.json_response(200, _detail(h, connect, ticket) if ticket else _listing(h, connect))
        data = body_of(h)
        with connect() as db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN IMMEDIATE')
            if ticket is None:
                ticket, created = _open_by_team(db, data, h.actor), True
            else:
                row = db.execute(TICKETS + ' WHERE t.id=?', (ticket,)).fetchone()
                if not row:
                    raise Refused(404, 'Ticket introuvable.')
                _act(db, dict(row), action, data, h.actor)
                created = action in ('messages', 'notes')
        return h.json_response(201 if created else 200, {'id': ticket})
    except Refused as refused:
        return h.json_response(refused.status, {'error': refused.message})
    except (ValueError, TypeError, KeyError):
        return h.json_response(400, {'error': 'Filtre invalide.' if method == 'GET' else 'Champs invalides.'})


# ---- Alerts ----

def reminders(db, today):
    """One line per situation that needs the team; no message text. The caller derives the priority from `due`."""
    items = []
    for r in db.execute('''SELECT t.id,t.title,t.due_on,t.status,o.name,p.ticket_id AS portal,COALESCE(a.username,'') AS assignee,
            (SELECT max(m.id) FROM support_messages m WHERE m.ticket_id=t.id) AS last_id,
            (SELECT date(max(e.created_at)) FROM support_events e WHERE e.ticket_id=t.id AND e.action='ROUVERT') AS reopened
            FROM customer_tickets t JOIN organizations o ON o.id=t.organization_id LEFT JOIN client_portal_tickets p ON p.ticket_id=t.id
            LEFT JOIN support_tickets s ON s.ticket_id=t.id LEFT JOIN accounts a ON a.id=s.assignee_id AND a.enabled=1
            WHERE t.status<>'RESOLU' ORDER BY t.id''').fetchall():
        ident, title, due, status, company, portal, assignee, last_id, reopened = r
        last = db.execute('SELECT side,date(created_at) FROM support_messages WHERE id=?', (last_id or 0,)).fetchone()
        who = ' · ' + (assignee or 'non affecté')

        def add(kind, entity, day, details):
            items.append(dict(kind=kind, oid=entity, label=company + ' · ' + title, due=day, details=details + who))
        late = due < today.isoformat()
        if late:
            add('TICKET_RETARD', ident, due, 'Échéance de support dépassée')
        # The last message is part of the identity: a new one is a new notification, unread for everyone.
        if reopened and status == 'OUVERT':
            add('TICKET_ROUVERT', f'{ident}/{last_id or 0}', reopened, 'Ticket rouvert, à reprendre')
        elif last and last[0] == 'CLIENT':
            add('TICKET_MESSAGE', f'{ident}/{last_id}', last[1], 'Message du client sans réponse')
        elif portal and not late and status != 'ATTENTE_CLIENT':
            add('TICKET', ident, due, 'Demande reçue de l’espace client')
    return items
