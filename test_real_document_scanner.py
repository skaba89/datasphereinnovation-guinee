"""Opt-in real scanner qualification of the synthetic HTTP document journey."""
import base64
import hashlib
import json
import os
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
import operations
import server
import test_server


class RealDocumentScannerTests(test_server.IntakeTests):
    @unittest.skipUnless(os.environ.get('DSIG_TEST_CLAMD_SOCKET'),
                         'explicit real scanner socket required')
    def test_real_scanner_restore_journey(self):
        socket_path = os.environ['DSIG_TEST_CLAMD_SOCKET']
        self.assertTrue(os.path.isabs(socket_path))
        root = Path(self.tmp.name)
        source = server.DB
        archive = root / 'documents.dsigbak'
        restored = root / 'restored.sqlite3'
        served = root / 'public'
        served.mkdir()
        admin = {'Authorization': 'Bearer ' + server.ADMIN_TOKEN,
                 'Content-Type': 'application/json'}
        route = '/api/admin/documents'
        with patch.dict(os.environ, {
            'DSIG_ENV': 'DEV',
            'DSIG_CLAMD_SOCKET': socket_path,
            'DSIG_DOCUMENT_KEY': Fernet.generate_key().decode(),
            'DSIG_DOCUMENT_PREVIOUS_KEY': '',
            'DSIG_BACKUP_KEY': Fernet.generate_key().decode(),
        }):
            profile = dict(name='Synthetic QA', email='qa@example.invalid',
                           role='Data Engineer', skills='Python', location='Guinee',
                           experience='5', availability='Immediate', notes='',
                           status='DISPONIBLE')
            status, body, _ = self.request('POST', '/api/admin/consultants', profile, admin)
            self.assertEqual(status, 201)
            entity = json.loads(body)['id']
            originals = [b'%PDF-1.4\nSynthetic QA version 1\n%%EOF',
                         b'%PDF-1.4\nSynthetic QA version 2\n%%EOF']
            ids = []
            for index, raw in enumerate(originals):
                payload = dict(category='CV', entity_id=entity, title='Synthetic QA',
                               content=base64.b64encode(raw).decode())
                if ids:
                    payload['previous_id'] = ids[-1]
                status, body, _ = self.request('POST', route, payload, admin)
                self.assertEqual(status, 201)
                result = json.loads(body)
                self.assertEqual(result['version'], index + 1)
                self.assertEqual(result['sha256'], hashlib.sha256(raw).hexdigest())
                ids.append(result['id'])
            operations.encrypted_backup(source, archive, served)
            before = archive.read_bytes()
            operations.restore_isolated(archive, restored, source, served)
            with closing(operations.readonly(restored)) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
                self.assertEqual(db.execute(
                    'SELECT previous_id,version FROM document_history WHERE document_id=?',
                    (ids[1],)).fetchone(), (ids[0], 2))
            with patch.object(server, 'DB', restored):
                for oid, raw in zip(ids, originals):
                    self.assertEqual(self.request('GET', route + '/' + oid)[0], 401)
                    code, body, headers = self.request('GET', route + '/' + oid, headers=admin)
                    self.assertEqual((code, body), (200, raw))
                    self.assertEqual(headers['Cache-Control'], 'no-store')
                with patch.dict(os.environ, {'DSIG_CLAMD_SOCKET': str(root / 'absent.sock')}):
                    self.assertEqual(self.request('GET', route + '/' + ids[0], headers=admin)[0], 503)
                code, body, _ = self.request('GET', route + '/' + ids[0], headers=admin)
                self.assertEqual((code, body), (200, originals[0]))
            self.assertEqual(archive.read_bytes(), before)
            with closing(operations.readonly(source)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM documents').fetchone()[0], 2)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([RealDocumentScannerTests('test_real_scanner_restore_journey')])
