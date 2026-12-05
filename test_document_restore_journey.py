"""Synthetic HTTP document backup/restore regression; no live data."""
import base64
import hashlib
import json
import os
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
import operations
import server
import test_server


class DocumentRestoreJourneyTests(test_server.IntakeTests):
    def test_document_restore_journey(self):
        root = Path(self.tmp.name)
        source = server.DB
        archive = root / 'synthetic.dsigbak'
        restored = root / 'restored.sqlite3'
        served = root / 'public'
        served.mkdir()
        key = Fernet.generate_key()
        admin = {'Authorization': 'Bearer ' + server.ADMIN_TOKEN,
                 'Content-Type': 'application/json'}
        route = '/api/admin/documents'
        with patch.dict(os.environ, {
            'DSIG_ENV': 'DEV',
            'DSIG_DOCUMENT_KEY': key.decode(),
            'DSIG_DOCUMENT_PREVIOUS_KEY': '',
            'DSIG_BACKUP_KEY': Fernet.generate_key().decode(),
        }), patch('antivirus.scan') as scanner:
            profile = dict(name='Synthetic QA', email='qa@example.invalid',
                           role='Data Engineer', skills='Python', location='Guinee',
                           experience='5', availability='Immediate', notes='',
                           status='DISPONIBLE')
            code, body, _ = self.request('POST', '/api/admin/consultants', profile, admin)
            self.assertEqual(code, 201)
            entity = json.loads(body)['id']
            originals = [b'%PDF-1.4\nSynthetic QA version 1\n%%EOF',
                         b'%PDF-1.4\nSynthetic QA version 2\n%%EOF']
            ids = []
            for index, raw in enumerate(originals):
                payload = dict(category='CV', entity_id=entity, title='Synthetic QA',
                               content=base64.b64encode(raw).decode())
                if ids:
                    payload['previous_id'] = ids[-1]
                code, body, _ = self.request('POST', route, payload, admin)
                self.assertEqual(code, 201)
                result = json.loads(body)
                self.assertEqual(result['version'], index + 1)
                self.assertEqual(result['sha256'], hashlib.sha256(raw).hexdigest())
                ids.append(result['id'])
            with closing(operations.readonly(source)) as db:
                rows = db.execute('SELECT id,ciphertext,sha256,size FROM documents').fetchall()
                self.assertEqual(len(rows), 2)
                for oid, encrypted, digest, size in rows:
                    raw = dict(zip(ids, originals))[oid]
                    self.assertNotEqual(encrypted, raw)
                    self.assertEqual(Fernet(key).decrypt(encrypted), raw)
                    self.assertEqual((digest, size), (hashlib.sha256(raw).hexdigest(), len(raw)))
            operations.encrypted_backup(source, archive, served)
            before = archive.read_bytes()
            operations.restore_isolated(archive, restored, source, served)
            with closing(operations.readonly(restored)) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
                self.assertEqual(db.execute('SELECT count(*) FROM documents').fetchone()[0], 2)
                self.assertEqual(db.execute(
                    'SELECT previous_id,version FROM document_history WHERE document_id=?',
                    (ids[1],)).fetchone(), (ids[0], 2))
            with patch.object(server, 'DB', restored):
                for oid, raw in zip(ids, originals):
                    self.assertEqual(self.request('GET', route + '/' + oid)[0], 401)
                    code, body, headers = self.request('GET', route + '/' + oid, headers=admin)
                    self.assertEqual((code, body), (200, raw))
                    self.assertEqual(headers['Cache-Control'], 'no-store')
                code, body, _ = self.request('GET', route, headers=admin)
                self.assertEqual(code, 200)
                listing = json.loads(body)
                self.assertEqual(listing['total'], 2)
                items = {item['id']: item for item in listing['items']}
                self.assertFalse(items[ids[0]]['current'])
                self.assertTrue(items[ids[1]]['current'])
                for item in items.values():
                    self.assertNotIn('ciphertext', item)
            self.assertEqual(scanner.call_count, 4)
            self.assertEqual(archive.read_bytes(), before)
            with closing(operations.readonly(source)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM documents').fetchone()[0], 2)


# Reuse the fixture without rediscovering all inherited tests.
def load_tests(loader, tests, pattern):
    import unittest
    return unittest.TestSuite([DocumentRestoreJourneyTests('test_document_restore_journey')])
