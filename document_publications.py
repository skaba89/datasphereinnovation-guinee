"""Explicit publication of one document version to one client organisation (V301/V307).

Nothing is published by default, and uploading a new version publishes nothing. An administrator
publishes one exact version to the organisation that owns the file, and can revoke it at any time.
Publications are never deleted: publishing again after a revocation adds a row.
A client read also requires the file to still belong to the organisation, so relinking an
opportunity withdraws access without waiting for a revocation.
"""
import json
import sqlite3
import uuid
from urllib.parse import urlsplit

import accounts

# Consultant CVs and expense receipts are internal: they can never be published.
OWNERS = {
    'CONTRAT': '''SELECT l.organization_id FROM missions m JOIN organization_links l ON l.opportunity_id=m.opportunity_id
        WHERE m.id=documents.entity_id''',
    'DEVIS': '''SELECT l.organization_id FROM quotes q JOIN organization_links l ON l.opportunity_id=q.opportunity_id
        WHERE q.id=documents.entity_id''',
}
OWNER = "CASE documents.category " + ' '.join(f"WHEN '{c}' THEN ({sql})" for c, sql in OWNERS.items()) + ' END'
VISIBLE = f'''FROM document_publications p JOIN documents ON documents.id=p.document_id
    LEFT JOIN document_history h ON h.document_id=documents.id
    WHERE p.organization_id=? AND p.revoked_at IS NULL AND ({OWNER})=p.organization_id'''


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS document_publications(
        id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
        organization_id TEXT NOT NULL REFERENCES organizations(id),
        published_by TEXT NOT NULL, published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        revoked_by TEXT, revoked_at TEXT)''')
    db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS document_publications_active
        ON document_publications(document_id) WHERE revoked_at IS NULL''')
    db.execute('CREATE INDEX IF NOT EXISTS document_publications_org ON document_publications(organization_id)')


def visible(db, organization):
    """Metadata of the versions currently published to this organisation."""
    return [dict(r) for r in db.execute(f'''SELECT documents.id,documents.title,documents.category,
        coalesce(h.version,1) AS version,documents.size,p.published_at {VISIBLE}
        ORDER BY p.published_at DESC,documents.id''', (organization,))]


def readable(db, organization, document):
    """The stored document when, and only when, this version is published to this organisation."""
    return db.execute(f'SELECT documents.* {VISIBLE} AND documents.id=?', (organization, document)).fetchone()


def state(db, document):
    row = db.execute(f'''SELECT documents.category,coalesce(h.version,1) AS version,o.id,o.name,o.kind FROM documents
        LEFT JOIN document_history h ON h.document_id=documents.id
        LEFT JOIN organizations o ON o.id=({OWNER}) WHERE documents.id=?''', (document,)).fetchone()
    if not row:
        return None
    if row['category'] not in OWNERS:
        blocked = 'Cette catégorie est interne et ne peut pas être publiée.'
    elif not row['id']:
        blocked = 'Le dossier n’est rattaché à aucune organisation.'
    elif row['kind'] != 'CLIENT':
        blocked = 'L’organisation rattachée n’est pas un client.'
    else:
        blocked = ''
    history = [dict(r) for r in db.execute('''SELECT p.organization_id,o.name AS organization,p.published_by,p.published_at,
        p.revoked_by,p.revoked_at FROM document_publications p JOIN organizations o ON o.id=p.organization_id
        WHERE p.document_id=? ORDER BY p.rowid DESC LIMIT 50''', (document,))]
    return {'version': row['version'], 'organization': {'id': row['id'], 'name': row['name']} if row['id'] and row['category'] in OWNERS else None,
            'blocked': blocked, 'published': bool(history) and history[0]['revoked_at'] is None, 'history': history}


def handle(h, connect, method):
    """/api/admin/documents/ID/publication — administrators only, like the document vault."""
    if not h.admin_authorized():
        return
    document = urlsplit(h.path).path.split('/')[4]
    if method == 'GET':
        with connect() as db:
            db.row_factory = sqlite3.Row
            result = state(db, document)
        return h.json_response(200, result) if result else h.json_response(404, {'error': 'Document introuvable.'})
    try:
        size = int(h.headers.get('Content-Length', '0'))
        if not 0 < size <= 1000 or h.headers.get_content_type() != 'application/json':
            raise ValueError()
        data = json.loads(h.rfile.read(size))
        # The administrator names the recipient shown on screen; the server checks it still owns the file.
        if not isinstance(data, dict) or set(data) != {'action', 'organization_id'} or data['action'] not in ('PUBLIER', 'RETIRER') \
                or not isinstance(data['organization_id'], str) or str(uuid.UUID(data['organization_id'])) != data['organization_id']:
            raise ValueError()
    except (ValueError, TypeError, UnicodeError):
        return h.json_response(400, {'error': 'Champs invalides.'})
    with connect() as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN IMMEDIATE')
        current = state(db, document)
        if not current:
            return h.json_response(404, {'error': 'Document introuvable.'})
        if data['action'] == 'PUBLIER':
            if current['blocked']:
                return h.json_response(409, {'error': current['blocked']})
            if current['organization']['id'] != data['organization_id']:
                return h.json_response(409, {'error': 'Le dossier est rattaché à une autre organisation. Actualisez.'})
            if current['published']:
                return h.json_response(409, {'error': 'Cette version a déjà une publication active. Retirez-la avant de publier à nouveau.'})
            db.execute('INSERT INTO document_publications(id,document_id,organization_id,published_by) VALUES(?,?,?,?)',
                       (str(uuid.uuid4()), document, data['organization_id'], h.actor))
        elif db.execute('''UPDATE document_publications SET revoked_by=?,revoked_at=CURRENT_TIMESTAMP
                WHERE document_id=? AND organization_id=? AND revoked_at IS NULL''', (h.actor, document, data['organization_id'])).rowcount != 1:
            return h.json_response(409, {'error': 'Aucune publication active pour cette organisation.'})
        accounts.event(db, h.actor, 'DOCUMENT_PUBLIE' if data['action'] == 'PUBLIER' else 'DOCUMENT_RETIRE', document)
        result = state(db, document)
    return h.json_response(200, result)
