"""Exercise session invalidation on a synthetic restored database."""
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


class RestoredSessionTests(test_server.IntakeTests):
    def test_existing_session_revoked_only_on_restored_copy(self):
        root = Path(self.tmp.name)
        source = server.DB
        archive = root / 'session-fixture.dsigbak'
        restored = root / 'restored.sqlite3'
        served = root / 'public'
        served.mkdir()
        admin = {'Authorization': 'Bearer ' + server.ADMIN_TOKEN,
                 'Content-Type': 'application/json'}
        credentials = {'username': 'restore.session.qa',
                       'password': 'fictitious-test-password-123'}
        with patch.dict(os.environ, {'DSIG_ENV': 'DEV',
                                     'DSIG_BACKUP_KEY': Fernet.generate_key().decode()}):
            server.authentication.ATTEMPTS.clear()
            self.addCleanup(server.authentication.ATTEMPTS.clear)
            status, body, _ = self.request('POST', '/api/admin/accounts',
                {'username': credentials['username'], 'role': 'COMPTABLE',
                 'consultant_id': ''}, admin)
            self.assertEqual(status, 201)
            account = json.loads(body)
            self.assertEqual(self.request('POST', '/api/auth/activate',
                credentials | {'key': account['key']})[0], 200)

            def login():
                status, body, _ = self.request('POST', '/api/auth/login', credentials)
                self.assertEqual(status, 200)
                return {'Authorization': 'Bearer ' + json.loads(body)['token']}

            previous = login()
            self.assertEqual(self.request('GET', '/api/admin/billing', headers=previous)[0], 200)
            self.assertEqual(self.request('GET', '/api/admin/documents', headers=previous)[0], 403)
            with closing(operations.readonly(source)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0], 1)
            operations.encrypted_backup(source, archive, served)
            before = archive.read_bytes()
            operations.restore_isolated(archive, restored, source, served)
            with closing(operations.readonly(restored)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0], 0)
                self.assertEqual(db.execute('SELECT count(*) FROM accounts WHERE id=?',
                                           (account['id'],)).fetchone()[0], 1)
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
            with patch.object(server, 'DB', restored):
                for route in ('/api/auth/me', '/api/admin/billing', '/api/admin/documents'):
                    self.assertEqual(self.request('GET', route, headers=previous)[0], 401)
                current = login()
                self.assertNotEqual(current, previous)
                self.assertEqual(self.request('GET', '/api/admin/billing', headers=current)[0], 200)
                self.assertEqual(self.request('GET', '/api/admin/documents', headers=current)[0], 403)
            self.assertEqual(self.request('GET', '/api/admin/billing', headers=previous)[0], 200)
            self.assertEqual(archive.read_bytes(), before)
            with closing(operations.readonly(source)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0], 1)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([RestoredSessionTests('test_existing_session_revoked_only_on_restored_copy')])
