"""Client documents: default deny, explicit publication per version, revocation, isolation, audit."""
import base64
import sqlite3
import unittest
from unittest.mock import patch

import antivirus
import documents
from test_business_routes import BusinessServer

PORTAL = '/api/admin/client-portal'


class ClientDocumentTests(unittest.TestCase):
    def setUp(self):
        self.s = BusinessServer(self)
        self.a, self.b = self.s.chain('doc-a'), self.s.chain('doc-b')
        self.client_a = self.s.session('CLIENT', 'client-a', organization=self.a['organization'])
        self.client_b = self.s.session('CLIENT', 'client-b', organization=self.b['organization'])
        self.admin = self.s.session('ADMIN')

    def listed(self, session):
        return [item['id'] for item in self.s.ok('GET', PORTAL + '?kind=documents', session=session)['items']]

    def download(self, document, session):
        return self.s.call('GET', f'{PORTAL}/documents/{document}', session=session)

    def publish(self, document, organization, action='PUBLIER', status=200, session=None):
        return self.s.ok('POST', f'/api/admin/documents/{document}/publication',
                         dict(action=action, organization_id=organization), session or self.admin, status)

    def upload(self, category, entity, content=b'x', **extra):
        pdf = base64.b64encode(b'%PDF-1.4\n' + content + b'\n%%EOF').decode()
        return self.s.ok('POST', '/api/admin/documents', dict(category=category, entity_id=entity, title='T', content=pdf) | extra, self.admin, 201)['id']

    def test_nothing_is_visible_by_default(self):
        before = self.s.fingerprint()
        for session in (self.client_a, self.client_b):
            self.assertEqual(self.listed(session), [])
            self.assertEqual(self.download(self.a['document'], session)[0], 404)
        self.assertEqual(self.s.call('GET', '/api/admin/documents/' + self.a['document'], session=self.client_a)[0], 403)
        self.assertEqual(self.s.fingerprint(), before)

    def test_publish_download_revoke_republish(self):
        doc, org = self.a['document'], self.a['organization']
        state = self.publish(doc, org)
        self.assertTrue(state['published'])
        item, = self.s.ok('GET', PORTAL + '?kind=documents', session=self.client_a)['items']
        self.assertEqual(set(item), {'id', 'title', 'category', 'version', 'size', 'published_at'})
        self.assertEqual(self.download(doc, self.client_a), (200, b'%PDF-1.4\ndoc-a\n%%EOF'))
        self.assertEqual(self.listed(self.client_b), [])
        code, body = self.download(doc, self.client_b)
        self.assertEqual((code, b'%PDF' in body), (404, False))
        self.publish(doc, org, status=409)
        self.assertFalse(self.publish(doc, org, 'RETIRER')['published'])
        self.assertEqual(self.listed(self.client_a), [])
        self.assertEqual(self.download(doc, self.client_a)[0], 404)
        self.publish(doc, org, 'RETIRER', status=409)
        history = self.publish(doc, org)['history']
        self.assertEqual([bool(h['revoked_at']) for h in history], [False, True])
        with self.s.db() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT action FROM access_events WHERE resource=? AND action LIKE 'DOCUMENT_%' ORDER BY id", (doc,))],
                             ['DOCUMENT_DEPOSE', 'DOCUMENT_PUBLIE', 'DOCUMENT_TELECHARGE_CLIENT', 'DOCUMENT_RETIRE', 'DOCUMENT_PUBLIE'])

    def test_new_version_is_not_published(self):
        self.publish(self.a['document'], self.a['organization'])
        newer = self.upload('CONTRAT', self.a['mission'], b'v2', previous_id=self.a['document'])
        self.assertEqual(self.listed(self.client_a), [self.a['document']])
        self.assertEqual(self.download(newer, self.client_a)[0], 404)
        self.assertFalse(self.s.ok('GET', f'/api/admin/documents/{newer}/publication', session=self.admin)['published'])

    def test_wrong_recipient_and_internal_categories_are_refused(self):
        self.publish(self.a['document'], self.b['organization'], status=409)
        quote = self.upload('DEVIS', self.a['quote'])
        self.publish(quote, self.a['organization'])
        self.assertEqual(self.listed(self.client_a), [quote])
        cv = self.upload('CV', self.a['consultant'])
        state = self.s.ok('GET', f'/api/admin/documents/{cv}/publication', session=self.admin)
        self.assertTrue(state['blocked'])
        self.assertIsNone(state['organization'])
        self.publish(cv, self.a['organization'], status=409)
        # Even a row written outside the application cannot expose an internal category.
        with self.s.db() as db, db:
            db.execute("INSERT INTO document_publications(id,document_id,organization_id,published_by) VALUES('x',?,?,'x')", (cv, self.a['organization']))
        self.assertNotIn(cv, self.listed(self.client_a))
        self.assertEqual(self.download(cv, self.client_a)[0], 404)

    def test_relinked_file_is_withdrawn_from_both_clients(self):
        self.publish(self.a['document'], self.a['organization'])
        with self.s.db() as db, db:
            db.execute('UPDATE organization_links SET organization_id=? WHERE opportunity_id=?', (self.b['organization'], self.a['opportunity']))
        for session in (self.client_a, self.client_b):
            self.assertEqual(self.listed(session), [])
            self.assertEqual(self.download(self.a['document'], session)[0], 404)
        self.publish(self.a['document'], self.a['organization'], 'RETIRER')  # still revocable

    def test_only_administrators_publish(self):
        for role in ('DIRECTION', 'COMMERCIAL', 'COMPTABLE'):
            self.publish(self.a['document'], self.a['organization'], status=403, session=self.s.session(role))
        self.publish(self.a['document'], self.a['organization'], status=403, session=self.client_a)
        for payload in ({}, {'action': 'PUBLIER'}, {'action': 'X', 'organization_id': self.a['organization']},
                        {'action': 'PUBLIER', 'organization_id': 'x'}, {'action': 'PUBLIER', 'organization_id': self.a['organization'], 'x': 1}):
            self.assertEqual(self.s.call('POST', f"/api/admin/documents/{self.a['document']}/publication", payload, self.admin)[0], 400)

    def test_client_download_keeps_vault_controls(self):
        doc = self.a['document']
        self.publish(doc, self.a['organization'])
        for error, code in ((antivirus.Infected, 422), (antivirus.Unavailable, 503)):
            with patch.object(antivirus, 'scan', side_effect=error):
                self.assertEqual(self.download(doc, self.client_a)[0], code)
        with patch.dict(documents.os.environ, {'DSIG_DOCUMENT_KEY': ''}):
            self.assertEqual(self.download(doc, self.client_a)[0], 503)
        with self.s.db() as db, db:
            db.execute('UPDATE documents SET sha256=? WHERE id=?', ('0' * 64, doc))
        self.assertEqual(self.download(doc, self.client_a)[0], 503)
        with self.s.db() as db, db:
            db.execute("DELETE FROM client_accounts WHERE account_id='client-a'")
        self.assertEqual(self.download(doc, self.client_a)[0], 403)

    def test_one_active_publication_per_version(self):
        self.publish(self.a['document'], self.a['organization'])
        with self.s.db() as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO document_publications(id,document_id,organization_id,published_by) VALUES('y',?,?,'x')",
                       (self.a['document'], self.b['organization']))


if __name__ == '__main__':
    unittest.main()
