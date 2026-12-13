"""AI triage suggestions for incoming requests: asynchronous, never applied, always decided by a person.

Disabled unless the AI gateway is configured for `request_triage` (see dsig_ai.py). A suggestion is stored
apart from the request: validating or rejecting it only records the decision. The priority is changed, if at
all, by a person saving the existing follow-up form. Job applications are never sent to the model.
"""
import json
import logging
import sqlite3
import threading
import uuid
from contextlib import closing

import accounts
import ai_request_triage
import dsig_ai

LOG = logging.getLogger('dsig.ai')
ROLES = ('ADMIN', 'COMMERCIAL')
EXCLUDED_NEEDS = ('Candidature spontanée',)
DECISIONS = ('VALIDEE', 'REJETEE')
MAX_RUNNING = 2
# Longer than the longest gateway timeout accepted by dsig_ai (240 s).
STALE = '-10 minutes'
FIELDS = ('id', 'state', 'created_at', 'actor', 'category', 'priority', 'summary', 'priority_withheld', 'model',
          'prompt_version', 'reason', 'decided_by', 'decided_at')
REASONS = {
    'invalid_output': 'La réponse du modèle n’est pas exploitable. Triez la demande manuellement.',
    'circuit_open': 'L’assistant IA est suspendu quelques instants après plusieurs échecs.',
    'interrupted': 'Le traitement a été interrompu.',
}


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS request_triage(
        id TEXT PRIMARY KEY, request_id TEXT NOT NULL REFERENCES requests(id), state TEXT NOT NULL,
        actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        category TEXT NOT NULL DEFAULT '', priority TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '',
        priority_withheld INTEGER NOT NULL DEFAULT 0, model TEXT NOT NULL DEFAULT '',
        prompt_version TEXT NOT NULL DEFAULT '', gateway_request_id TEXT NOT NULL DEFAULT '',
        reason TEXT NOT NULL DEFAULT '', decided_by TEXT NOT NULL DEFAULT '', decided_at TEXT NOT NULL DEFAULT '')''')
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS request_triage_running ON request_triage(request_id) WHERE state='EN_COURS'")
    db.execute('CREATE INDEX IF NOT EXISTS request_triage_request ON request_triage(request_id)')


def available():
    try:
        config = dsig_ai.load_config()
    except dsig_ai.ConfigError:
        LOG.error('dsig_ai_misconfigured')
        return False
    return bool(config and config.allows(ai_request_triage.FEATURE))


def forget(db, request_id):
    """Erasure: the summary is derived from the client's message and goes with it."""
    db.execute('DELETE FROM request_triage WHERE request_id=?', (request_id,))


def latest(db, request_id):
    row = db.execute(f"SELECT {','.join(FIELDS)} FROM request_triage WHERE request_id=? ORDER BY rowid DESC LIMIT 1",
                     (request_id,)).fetchone()
    if not row:
        return None
    item = dict(zip(FIELDS, tuple(row)))
    item['priority_withheld'] = bool(item['priority_withheld'])
    item['message'] = REASONS.get(item['reason']) or dsig_ai.MESSAGES.get(item['reason'], dsig_ai.MESSAGES['unavailable']) \
        if item['state'] == 'ECHEC' else ''
    return item


def finish(connect, ident, request):
    """Background half. A row deleted meanwhile by an erasure is not recreated."""
    try:
        outcome = ai_request_triage.suggest(request)
        found = outcome.get('suggestion') or {}
        values = ('PRETE' if outcome['ok'] else 'ECHEC', found.get('categorie') or '', found.get('priorite') or '',
                  found.get('resume') or '', int('priorite_ecartee' in found), outcome.get('model') or '',
                  outcome.get('prompt_version') or '', outcome.get('request_id') or '', outcome.get('reason') or '')
    except Exception:  # noqa: BLE001 - the row must leave EN_COURS whatever happened
        LOG.error('dsig_ai_triage_failed')
        values = ('ECHEC', '', '', '', 0, '', '', '', 'error')
    with closing(connect()) as db, db:
        db.execute('''UPDATE request_triage SET state=?,category=?,priority=?,summary=?,priority_withheld=?,model=?,
            prompt_version=?,gateway_request_id=?,reason=? WHERE id=? AND state='EN_COURS' ''', (*values, ident))


def start(h, connect, request_id):
    if not available():
        return h.json_response(503, {'error': dsig_ai.MESSAGES['disabled']})
    ident = str(uuid.uuid4())
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT besoin,solution,message,email FROM requests WHERE id=?', (request_id,)).fetchone()
        if not row:
            return h.json_response(404, {'error': 'Demande introuvable.'})
        need, solution, message, email = tuple(row)
        if not email or need in EXCLUDED_NEEDS:
            return h.json_response(409, {'error': 'Cette demande ne peut pas être soumise à l’assistant IA.'})
        db.execute("UPDATE request_triage SET state='ECHEC',reason='interrupted' WHERE state='EN_COURS' AND created_at<datetime('now',?)", (STALE,))
        if db.execute("SELECT count(*) FROM request_triage WHERE state='EN_COURS'").fetchone()[0] >= MAX_RUNNING:
            return h.json_response(429, {'error': dsig_ai.MESSAGES['busy']})
        try:
            db.execute("INSERT INTO request_triage(id,request_id,state,actor) VALUES(?,?,'EN_COURS',?)", (ident, request_id, h.actor))
        except sqlite3.IntegrityError:
            return h.json_response(409, {'error': 'Une suggestion est déjà en cours pour cette demande.'})
        accounts.event(db, h.actor, 'IA_TRI_DEMANDE', request_id)
    threading.Thread(target=finish, args=(connect, ident, dict(besoin=need, solution=solution, message=message)), daemon=True).start()
    return h.json_response(202, {'id': ident, 'state': 'EN_COURS'})


def decide(h, connect, request_id, payload):
    if set(payload) != {'id', 'decision'} or payload['decision'] not in DECISIONS or not isinstance(payload['id'], str):
        raise ValueError()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        current = latest(db, request_id)
        if not current or current['id'] != payload['id'] or current['state'] != 'PRETE':
            return h.json_response(409, {'error': 'La suggestion a changé. Actualisez la liste.'})
        db.execute('UPDATE request_triage SET state=?,decided_by=?,decided_at=CURRENT_TIMESTAMP WHERE id=?',
                   (payload['decision'], h.actor, payload['id']))
        accounts.event(db, h.actor, 'IA_TRI_' + payload['decision'], request_id)
        return h.json_response(200, {'suggestion': latest(db, request_id)})


def handle(h, connect, method, request_id):
    if not h.admin_authorized():
        return
    if h.role not in ROLES:
        return h.json_response(403, {'error': 'Action non autorisée.'})
    if method == 'GET':
        with connect() as db:
            if not db.execute('SELECT 1 FROM requests WHERE id=?', (request_id,)).fetchone():
                return h.json_response(404, {'error': 'Demande introuvable.'})
            return h.json_response(200, {'available': available(), 'suggestion': latest(db, request_id)})
    try:
        size = int(h.headers.get('Content-Length', '0'))
        if not 0 < size <= 1024 or h.headers.get_content_type() != 'application/json':
            raise ValueError()
        payload = json.loads(h.rfile.read(size))
        if not isinstance(payload, dict) or (method == 'POST' and payload):
            raise ValueError()
        return start(h, connect, request_id) if method == 'POST' else decide(h, connect, request_id, payload)
    except (ValueError, TypeError):
        return h.json_response(400, {'error': 'Demande de suggestion invalide.'})
