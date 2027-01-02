"""P06: offline encrypted restore of two fictional organizations; real DB and projections.

No server process, external storage, real data or live credentials. The schemas
come from their owning modules; the intake tables are local test fixtures.
"""
import hashlib
import os
import secrets
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.fernet import Fernet

import accounts
import billing
import client_portal
import consultants
import contracts
import crm
import document_publications
import documents
import missions
import notifications
import operations
import organizations
import quotes
import tenders
import treasury


class RestoreIsolationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'fixture-source.sqlite3'
        self.archive = self.root / 'fixture.dsigbak'
        self.restored = self.root / 'fixture-restored.sqlite3'
        self.served = self.root / 'unused-web'
        self.backup_key = Fernet.generate_key()
        self.doc_key = Fernet(Fernet.generate_key())
        environment = patch.dict(os.environ, {'DSIG_BACKUP_KEY': self.backup_key.decode()})
        environment.start()
        self.addCleanup(environment.stop)
        self.tokens = {}
        with closing(sqlite3.connect(self.source)) as db:
            db.execute("CREATE TABLE requests(id TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,"
                       " nom TEXT NOT NULL, org TEXT NOT NULL, email TEXT NOT NULL, besoin TEXT NOT NULL,"
                       " solution TEXT NOT NULL, message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'NOUVELLE',"
                       " telephone TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT 'fr')")
            db.execute("CREATE TABLE request_events(id INTEGER PRIMARY KEY, request_id TEXT NOT NULL REFERENCES requests(id),"
                       " created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, previous_status TEXT NOT NULL, new_status TEXT NOT NULL)")
            for module in (accounts, organizations, crm, quotes, missions, billing, contracts, treasury, documents,
                           document_publications, notifications, tenders, consultants, client_portal):
                module.schema(db)
            db.execute('PRAGMA foreign_keys=ON')
            for label, amount in (('a', '1000'), ('b', '2000')):
                self.populate(db, label, amount)
            db.commit()
        operations.verify(self.source)
        self.source_hash = hashlib.sha256(self.source.read_bytes()).digest()
        operations.encrypted_backup(self.source, self.archive, self.served)

    def populate(self, db, label, amount):
        org, account, opp, quote, mission, invoice, doc = [
            f'fixture-{kind}-{label}' for kind in ('org', 'acct', 'opp', 'quote', 'mission', 'invoice', 'doc')]
        db.execute('INSERT INTO organizations(id,name,name_key,kind,country,notes) VALUES(?,?,?,?,?,?)',
                   (org, org, org, 'CLIENT', 'fixture', ''))
        db.execute('INSERT INTO accounts(id,username,role,key_hash) VALUES(?,?,?,?)',
                   (account, account, 'CLIENT', accounts.digest(secrets.token_urlsafe(32))))
        db.execute('INSERT INTO credentials VALUES(?,?,?)', (account, 'fixture-salt', 'fixture-verifier'))
        db.execute('INSERT INTO mfa(account_id,secret,enabled) VALUES(?,?,1)', (account, 'fixture-not-a-secret'))
        db.execute('INSERT INTO client_accounts VALUES(?,?)', (account, org))
        token = 'dsig_' + secrets.token_urlsafe(32)
        self.tokens[label] = token
        db.execute('INSERT INTO sessions VALUES(?,?,?)', (accounts.digest(token), account, int(time.time()) + 600))
        db.execute('''INSERT INTO opportunities(id,company,contact,email,title,mode,skills,consultant_id,
                    next_action,followup,notes,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                   (opp, org, '', '', 'Fixture', 'FORFAIT', '', '', '', '', '', 'GAGNE'))
        db.execute('INSERT INTO organization_links VALUES(?,?)', (opp, org))
        db.execute('''INSERT INTO quotes(id,opportunity_id,title,scope,mode,currency,days,rate,daily_cost,expenses,
                   fixed_price,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                   (quote, opp, quote, 'Fixture', 'FORFAIT', 'GNF', '1', '0', '0', '0', amount, 'ACCEPTE'))
        db.execute('''INSERT INTO missions(id,quote_id,opportunity_id,consultant_id,contract_ref,start_date,end_date)
                   VALUES(?,?,?,?,?,?,?)''', (mission, quote, opp, '', 'contract-' + label, '2026-01-01', '2026-12-31'))
        db.execute('INSERT INTO invoices(id,mission_id,reference,amount,due_date) VALUES(?,?,?,?,?)',
                   (invoice, mission, invoice, amount, '2026-06-30'))
        raw = ('fixture-document-' + label).encode()
        db.execute('''INSERT INTO documents(id,category,entity_id,title,size,sha256,ciphertext,actor)
                   VALUES(?,?,?,?,?,?,?,?)''',
                   (doc, 'CONTRAT', mission, doc, len(raw), hashlib.sha256(raw).hexdigest(),
                    self.doc_key.encrypt(raw), 'fixture'))
        db.execute('INSERT INTO document_history(document_id,version) VALUES(?,1)', (doc,))
        db.execute('INSERT INTO document_publications(id,document_id,organization_id,published_by) VALUES(?,?,?,?)',
                   ('pub-' + label, doc, org, 'fixture'))
        db.execute('''INSERT INTO customer_tickets(id,organization_id,title,priority,due_on,status,opened_on,actor)
                   VALUES(?,?,?,?,?,?,?,?)''',
                   ('ticket-' + label, org, 'ticket-' + label, 'NORMALE', '2026-01-10', 'OUVERT', '2026-01-01', 'fixture'))
        db.execute('INSERT INTO client_portal_tickets VALUES(?,?,?)', ('ticket-' + label, account, 'fixture-request-' + label))

    def restore(self):
        operations.restore_isolated(self.archive, self.restored, self.source, self.served)
        operations.verify(self.restored)

    def binding(self, db, account, token):
        request = SimpleNamespace(actor_id=account, headers={'Cookie': 'dsig_session=' + token})
        return client_portal.bound_organization(db, request)

    def assert_organization(self, db, own, other):
        org = 'fixture-org-' + own
        self.assertEqual([x['reference'] for x in client_portal.records(db, org, 'contracts')], ['contract-' + own])
        self.assertEqual([x['reference'] for x in client_portal.records(db, org, 'invoices')], ['fixture-invoice-' + own])
        self.assertEqual([x['name'] for x in client_portal.records(db, org, 'access')], ['fixture-acct-' + own])
        self.assertEqual([x['id'] for x in client_portal.records(db, org, 'tickets')], ['ticket-' + own])
        self.assertEqual([x['id'] for x in client_portal.records(db, org, 'documents')], ['fixture-doc-' + own])
        self.assertIsNone(document_publications.readable(db, org, 'fixture-doc-' + other))
        visible = document_publications.readable(db, org, 'fixture-doc-' + own)
        self.assertEqual(self.doc_key.decrypt(visible['ciphertext']), ('fixture-document-' + own).encode())
        self.assertEqual(client_portal.records(db, 'fixture-nonexistent', 'contracts'), [])

    def test_isolation_and_encrypted_document_survive_restore(self):
        self.restore()
        self.assertNotIn(b'fixture-org-a', self.archive.read_bytes())
        for path in (self.source, self.restored):
            with closing(operations.readonly(path)) as db:
                db.row_factory = sqlite3.Row
                self.assert_organization(db, 'a', 'b')
                self.assert_organization(db, 'b', 'a')
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).digest(), self.source_hash)

    def test_old_sessions_denied_after_restore_and_new_session_bound(self):
        with closing(operations.readonly(self.source)) as db:
            self.assertEqual(self.binding(db, 'fixture-acct-a', self.tokens['a'])[0], 'fixture-org-a')
        self.restore()
        with closing(sqlite3.connect(self.restored)) as db:
            for label in ('a', 'b'):
                self.assertIsNone(self.binding(db, 'fixture-acct-' + label, self.tokens[label]))
            fresh = 'dsig_' + secrets.token_urlsafe(32)
            db.execute('INSERT INTO sessions VALUES(?,?,?)',
                       (accounts.digest(fresh), 'fixture-acct-b', int(time.time()) + 600))
            self.assertEqual(self.binding(db, 'fixture-acct-b', fresh)[0], 'fixture-org-b')
            self.assertIsNone(self.binding(db, 'fixture-acct-a', fresh))
            db.commit()

    def test_restored_changes_do_not_modify_source_or_other_organization(self):
        self.restore()
        with closing(sqlite3.connect(self.restored)) as db:
            db.execute("UPDATE document_publications SET revoked_at=CURRENT_TIMESTAMP WHERE organization_id='fixture-org-a'")
            db.commit()
            db.row_factory = sqlite3.Row
            self.assertEqual(client_portal.records(db, 'fixture-org-a', 'documents'), [])
            self.assert_organization(db, 'b', 'a')
        with closing(operations.readonly(self.source)) as db:
            db.row_factory = sqlite3.Row
            self.assert_organization(db, 'a', 'b')
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).digest(), self.source_hash)

    def test_refused_restore_leaves_no_candidate_or_source_change(self):
        with self.assertRaises(ValueError):
            operations.restore_isolated(self.archive, self.restored, self.source, self.served,
                                        key=Fernet(Fernet.generate_key()))
        self.assertFalse(self.restored.exists())
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).digest(), self.source_hash)


if __name__ == '__main__':
    unittest.main()
