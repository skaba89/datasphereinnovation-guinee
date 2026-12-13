"""Tender requirements: rule-based extraction, compliance matrix and human validation (V312).

The pasted text is analysed in memory and never stored. Proposals become requirements only when a
person adds them, and a requirement is compliant only when a person records the supporting evidence.
No model, no external call, no submission.
"""
import json
import re
import sqlite3
import unicodedata
import uuid
from datetime import date
from urllib.parse import urlsplit

import accounts

CATEGORIES = ('PIECE', 'TECHNIQUE', 'FINANCIER', 'DELAI', 'ADMINISTRATIF')
STATES = ('A_ANALYSER', 'CONFORME', 'PARTIEL', 'NON_CONFORME', 'SANS_OBJET')
MAX_TEXT, MAX_ITEMS, MAX_LABEL = 100_000, 200, 400

STRONG = re.compile(r"\b(doi(?:t|vent)|devr(?:a|ont)|obligatoire(?:s|ment)?|exigee?s?|requis(?:es?)?|imperative?ment|sous peine|"
                    r"a fournir|fournir|joindre|must|shall|required|mandatory)\b")
SOFT = re.compile(r"\b(souhaitee?s?|facultati(?:f|ve)s?|optionnel(?:le)?s?|de preference|optional|preferred)\b")
KINDS = (
    ('PIECE', re.compile(r"\b(attestations?|certificats?|extraits?|registre|statuts|cautions?|garantie de soumission|quitus|bilans?|"
                         r"etats? financiers?|rccm|nif|cnss|pouvoir|lettre de soumission|cv|curriculum|agrements?|declarations?|"
                         r"pieces?|formulaires?|certificates?|bid bond)\b")),
    ('DELAI', re.compile(r"\b(delais?|date limite|calendrier|planning|deadline|schedule|au plus tard)\b")),
    ('FINANCIER', re.compile(r"\b(prix|montants?|budget|paiements?|offre financiere|bordereau|chiffre d'affaires|price|payment|turnover)\b")),
    ('ADMINISTRATIF', re.compile(r"\b(plis?|enveloppes?|depot|signature|signee?s?|cachet|exemplaires?|groupement|envelope)\b")),
)
BULLET = re.compile(r"^\s*(?:[-–—•*▪◦]|\(?[0-9]{1,2}[.)]|\(?[a-z][.)])\s+")
MONTHS = {name: n for n, name in enumerate(('janvier', 'fevrier', 'mars', 'avril', 'mai', 'juin', 'juillet', 'aout',
                                           'septembre', 'octobre', 'novembre', 'decembre'), 1)}
DATE = re.compile(r"\b(\d{1,2})(?:er)?[\s/.-]+(\d{1,2}|" + '|'.join(MONTHS) + r")[\s/.-]+(\d{4})\b")
SUBMISSION = re.compile(r"\b(date limite|au plus tard|remise des (?:offres|plis)|depot des (?:offres|plis))\b")
CURRENCIES = {'GNF': r'gnf|francs? guineens?', 'EUR': r'eur|euros?|€', 'USD': r'usd|dollars?|\$', 'XOF': r'xof|fcfa|f cfa'}


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS tender_requirements(
        id TEXT PRIMARY KEY, tender_id TEXT NOT NULL REFERENCES tenders(id), label TEXT NOT NULL, category TEXT NOT NULL,
        mandatory INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'A_ANALYSER', evidence TEXT NOT NULL DEFAULT '',
        reviewer TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, reviewed_at TEXT NOT NULL DEFAULT '')''')
    db.execute('CREATE INDEX IF NOT EXISTS tender_requirements_tender ON tender_requirements(tender_id)')
    db.execute('''CREATE TABLE IF NOT EXISTS tender_requirement_events(
        id INTEGER PRIMARY KEY, requirement_id TEXT NOT NULL, status TEXT NOT NULL, evidence TEXT NOT NULL,
        actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')


def plain(text):
    """Lower case without accents, so one spelling of each rule is enough."""
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold().replace('’', "'")) if not unicodedata.combining(c))


def category(text):
    return next((name for name, rule in KINDS if rule.search(text)), 'TECHNIQUE')


def extract(text):
    """Proposed requirements, in document order. A bullet inherits the obligation of the heading above it."""
    found, seen, heading = [], set(), None
    for line in text.splitlines():
        if not line.strip():
            continue
        bullet = BULLET.match(line)
        body = BULLET.sub('', line).strip()
        if body.endswith(':'):
            rule = plain(body)
            heading = rule if STRONG.search(rule) or SOFT.search(rule) or KINDS[0][1].search(rule) else None
            continue
        if not bullet:
            heading = None
        # An abbreviation such as « n° 3. » may split a sentence: the reader reviews every proposal anyway.
        for sentence in [body] if bullet else re.split(r'(?<=[.;!?])\s+(?=[A-ZÀ-Ý])', body):
            rule = plain(sentence)
            if not (STRONG.search(rule) or SOFT.search(rule) or heading):
                continue
            label = ' '.join(sentence.split()).rstrip(' ;.,')[:MAX_LABEL]
            if len(label) < 3 or plain(label) in seen:
                continue
            seen.add(plain(label))
            soft = SOFT.search(rule) or (heading and SOFT.search(heading) and not STRONG.search(rule))
            kind = category(rule)
            if heading and kind == 'TECHNIQUE' and KINDS[0][1].search(heading):
                kind = 'PIECE'
            found.append({'label': label, 'category': kind, 'mandatory': not soft})
            if len(found) == MAX_ITEMS:
                return found
    return found


def inconsistencies(text, tender):
    """Differences between the document and the register, for a person to check."""
    found, rule = [], plain(text)
    for line in rule.splitlines():
        if not SUBMISSION.search(line):
            continue
        for day, month, year in DATE.findall(line):
            try:
                value = date(int(year), MONTHS.get(month) or int(month), int(day)).isoformat()
            except ValueError:
                continue
            message = f'Le document indique une date limite au {value}, le dossier au {tender["deadline"]}.'
            if value != tender['deadline'] and message not in found:
                found.append(message)
    reference = plain(tender['reference']).strip()
    if reference and reference not in rule:
        found.append(f'La référence « {tender["reference"]} » du dossier est absente du document.')
    present = [code for code, names in CURRENCIES.items() if re.search(r'(?<![a-z])(?:' + names + r')(?![a-z])', rule)]
    if tender['budget'] and present and tender['currency'] not in present:
        found.append(f'Le document mentionne {", ".join(present)}, le budget du dossier est en {tender["currency"]}.')
    return found


def rows(db, tid):
    return [dict(zip(('id', 'label', 'category', 'mandatory', 'status', 'evidence', 'reviewer', 'version', 'reviewed_at'), row))
            for row in db.execute('''SELECT id,label,category,mandatory,status,evidence,reviewer,version,reviewed_at
                FROM tender_requirements WHERE tender_id=? ORDER BY mandatory DESC,category,rowid''', (tid,))]


def summary(items):
    required = [x for x in items if x['mandatory']]
    return {'total': len(items), 'mandatory': len(required),
            'to_review': sum(x['status'] == 'A_ANALYSER' for x in required),
            'compliant': sum(x['status'] in ('CONFORME', 'SANS_OBJET') for x in required),
            'missing_documents': [x['label'] for x in required if x['category'] == 'PIECE' and x['status'] not in ('CONFORME', 'SANS_OBJET')],
            'blocking': [x['label'] for x in required if x['status'] == 'NON_CONFORME']}


def unreviewed(db, tid):
    """Mandatory requirements nobody has reviewed: the file cannot be marked as submitted."""
    return db.execute("SELECT count(*) FROM tender_requirements WHERE tender_id=? AND mandatory=1 AND status='A_ANALYSER'", (tid,)).fetchone()[0]


def add(db, tid, v, actor):
    if not isinstance(v, dict) or set(v) != {'items'} or not isinstance(v['items'], list) or not 0 < len(v['items']) <= MAX_ITEMS:
        raise ValueError()
    known = {plain(row[0]) for row in db.execute('SELECT label FROM tender_requirements WHERE tender_id=?', (tid,))}
    if len(known) + len(v['items']) > 2 * MAX_ITEMS:
        raise ValueError()
    added = 0
    for item in v['items']:
        if not isinstance(item, dict) or set(item) != {'label', 'category', 'mandatory'} or item['category'] not in CATEGORIES \
                or type(item['mandatory']) is not bool or not isinstance(item['label'], str):
            raise ValueError()
        label = ' '.join(item['label'].split())
        if not 3 <= len(label) <= MAX_LABEL or any(ord(c) < 32 for c in label):
            raise ValueError()
        if plain(label) in known:
            continue
        known.add(plain(label))
        db.execute('INSERT INTO tender_requirements(id,tender_id,label,category,mandatory) VALUES(?,?,?,?,?)',
                   (str(uuid.uuid4()), tid, label, item['category'], int(item['mandatory'])))
        added += 1
    accounts.event(db, actor, 'EXIGENCES_AJOUTEES', tid)
    return added


def review(db, rid, v, actor):
    if not isinstance(v, dict) or set(v) != {'version', 'status', 'evidence'} or type(v['version']) is not int or v['status'] not in STATES \
            or not isinstance(v['evidence'], str) or len(v['evidence']) > 1000 or '\x00' in v['evidence']:
        raise ValueError()
    evidence = v['evidence'].strip()
    if v['status'] != 'A_ANALYSER' and not evidence:
        raise ValueError()
    if not db.execute('SELECT 1 FROM tender_requirements WHERE id=?', (rid,)).fetchone():
        raise LookupError()
    if db.execute('''UPDATE tender_requirements SET status=?,evidence=?,reviewer=?,reviewed_at=CURRENT_TIMESTAMP,version=version+1
            WHERE id=? AND version=?''', (v['status'], evidence, actor, rid, v['version'])).rowcount != 1:
        raise sqlite3.IntegrityError('version')
    db.execute('INSERT INTO tender_requirement_events(requirement_id,status,evidence,actor) VALUES(?,?,?,?)', (rid, v['status'], evidence, actor))
    accounts.event(db, actor, 'EXIGENCE_EVALUEE', rid)


def body(h, limit):
    size = int(h.headers.get('Content-Length', '0'))
    if not 0 < size <= limit or h.headers.get_content_type() != 'application/json':
        raise ValueError()
    return json.loads(h.rfile.read(size))


def handle(h, connect, method, action, oid):
    """action: 'matrix' (GET, POST), 'extract' (POST) for a tender; 'review' (PATCH) for a requirement."""
    if not h.admin_authorized():
        return
    if (h.headers.get('Origin') and h.headers['Origin'] != h.expected_origin()) or h.headers.get('Sec-Fetch-Site') == 'cross-site':
        return h.json_response(403, {'error': 'Origine non autorisée.'})
    try:
        if action == 'review':
            v = body(h, 16_000)
            with connect() as db:
                db.execute('BEGIN IMMEDIATE')
                review(db, oid, v, h.actor)
            return h.json_response(200, {'id': oid, 'version': v['version'] + 1})
        with connect() as db:
            found = db.execute('SELECT title,reference,deadline,currency,budget FROM tenders WHERE id=?', (oid,)).fetchone()
            if not found:
                raise LookupError()
            tender = dict(zip(('title', 'reference', 'deadline', 'currency', 'budget'), found))
            if method == 'GET':
                if urlsplit(h.path).query:
                    raise ValueError()
                items = rows(db, oid)
                return h.json_response(200, {'title': tender['title'], 'items': items, 'summary': summary(items),
                                             'can_write': accounts.allowed(h.role, 'tenders', 'POST')})
        if action == 'extract':
            v = body(h, 4 * MAX_TEXT)
            if not isinstance(v, dict) or set(v) != {'text'} or not isinstance(v['text'], str) or not v['text'].strip() or len(v['text']) > MAX_TEXT:
                raise ValueError()
            return h.json_response(200, {'proposals': extract(v['text']), 'inconsistencies': inconsistencies(v['text'], tender),
                                         'ai_generated': False, 'stored': False})
        v = body(h, 1_000_000)
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            added = add(db, oid, v, h.actor)
        return h.json_response(201, {'added': added})
    except (ValueError, TypeError, UnicodeError):
        return h.json_response(400, {'error': 'Exigence invalide. Une évaluation demande une justification.'})
    except LookupError:
        return h.json_response(404, {'error': 'Dossier ou exigence introuvable.'})
    except sqlite3.IntegrityError:
        return h.json_response(409, {'error': 'Exigence modifiée par une autre personne. Actualisez.'})
