"""Import public contact requests into the CRM from an encrypted bundle (V273).

The public contact service and the CRM share no network, database or at-rest key. An operator
carries an encrypted, authenticated bundle one way and its encrypted receipt back:

  contact_service.py --export-crm > bundle
  contact_import.py --apply < bundle > receipt     (without --apply: validation only)
  contact_service.py --confirm-crm < receipt

- Idempotent: the public reference is the primary key of the CRM request. Importing the same
  bundle again, or a bundle interrupted half-way, never creates a second request or prospect.
- One transaction per request: request, CRM prospect, assignment and audit are stored together or not at all.
- No e-mail is queued or sent: the public service already acknowledged the request to the visitor.
- The visitor's language (fr/en) is kept, so the commercial answers in that language (V390).
- Qualification stays a human action (request_conversion).
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken

import accounts
import contact_form
import lead_automation

ACTOR = 'SYSTEME:transfert-contact'
BUNDLE, RECEIPT = 'dsig-contact-bundle/1', 'dsig-contact-receipt/1'
TRANSFER_TTL = 86400
MAX_BUNDLE = 4 * 1024 * 1024
FIELDS = {'id', 'created_at', 'besoin', 'language', 'nom', 'org', 'email', 'telephone', 'solution', 'message'}
UUID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')


def transfer_cipher():
    try:
        return Fernet(os.environ.get('DSIG_CONTACT_TRANSFER_KEY', '').encode())
    except (ValueError, TypeError):
        raise SystemExit('DSIG_CONTACT_TRANSFER_KEY manquante ou invalide (clé Fernet requise).')


def read_bundle(token, transfer):
    try:
        bundle = json.loads(transfer.decrypt(token.strip(), ttl=TRANSFER_TTL))
    except InvalidToken:
        raise ValueError('Lot illisible, falsifié ou expiré.')
    if not isinstance(bundle, dict) or bundle.get('kind') != BUNDLE or not isinstance(bundle.get('items'), list):
        raise ValueError('Lot invalide.')
    ids = [item.get('id') if isinstance(item, dict) else None for item in bundle['items']]
    if not all(isinstance(rid, str) and UUID.fullmatch(rid) for rid in ids) or len(set(ids)) != len(ids):
        raise ValueError('Références invalides ou en double dans le lot.')
    return bundle['items']


def validated(item):
    """Same rules as the public intake, applied again: the bundle is not trusted to be well-formed."""
    if set(item) != FIELDS:
        raise ValueError('Champs inattendus.')
    created = datetime.strptime(item['created_at'], '%Y-%m-%d %H:%M:%S')
    form = {key: value for key, value in item.items() if key not in ('id', 'created_at')}
    values = contact_form.validate(form | {'consent': True, 'website': ''}, needs=contact_form.PUBLIC_NEEDS,
                                   demo_requires_solution=False)
    if item['language'] not in ('fr', 'en'):
        raise ValueError('Langue invalide.')
    return values, created.date()


def import_item(db, item):
    """Store one request. The caller owns the transaction. Returns the outcome."""
    values, received = validated(item)
    rid = item['id']
    existing = db.execute('SELECT email,message FROM requests WHERE id=?', (rid,)).fetchone()
    if existing:
        # An empty e-mail means the CRM copy was anonymised since: never restore erased data.
        if existing[0] and existing != (values['email'], values['message']):
            raise ValueError('Référence déjà utilisée par une autre demande.')
        return 'ALREADY_IMPORTED'
    db.execute('INSERT INTO requests(id,created_at,nom,org,email,besoin,solution,message,telephone,language) VALUES (?,?,?,?,?,?,?,?,?,?)',
               (rid, item['created_at'], *(values[k] for k in contact_form.SIZES), values['telephone'], item['language']))
    # The 48 h follow-up runs from the reception date, so a late transfer shows up as overdue.
    lead_automation.on_request(db, rid, values, received)
    accounts.event(db, ACTOR, 'DEMANDE_IMPORTEE', rid)
    return 'IMPORTED'


def import_items(connect, items, apply=False):
    results = {}
    for item in items:
        db = connect()
        try:
            db.execute('BEGIN IMMEDIATE')
            outcome = import_item(db, item)
            db.commit() if apply else db.rollback()
        except (ValueError, TypeError, sqlite3.IntegrityError):
            db.rollback()
            outcome = 'REJECTED'
        finally:
            db.close()
        results[item['id']] = outcome
    return results


def main(argv=None):
    import server
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apply', action='store_true', help='store the requests and print the encrypted receipt')
    args = parser.parse_args(argv)
    transfer = transfer_cipher()
    raw = sys.stdin.read(MAX_BUNDLE + 1)
    if len(raw) > MAX_BUNDLE:
        raise SystemExit('Lot trop volumineux.')
    try:
        items = read_bundle(raw.encode(), transfer)
    except ValueError as error:
        raise SystemExit(str(error))
    results = import_items(server.connect, items, args.apply)
    summary = {outcome: sum(value == outcome for value in results.values()) for outcome in ('IMPORTED', 'ALREADY_IMPORTED', 'REJECTED')}
    print(json.dumps({'applied': args.apply, **summary}), file=sys.stderr)
    if args.apply:  # a validation run never yields a receipt
        print(transfer.encrypt(json.dumps({'kind': RECEIPT, 'results': results}).encode()).decode())


if __name__ == '__main__':
    main()
