"""Synthetic MFA enrollment response and cache-control regression."""
import json
import unittest
from contextlib import closing

import server
import test_server


class EnrollmentConfidentialityTests(test_server.IntakeTests):
    def test_enrollment_and_recovery_responses_are_private(self):
        server.authentication.ATTEMPTS.clear()
        self.addCleanup(server.authentication.ATTEMPTS.clear)
        admin = {'Authorization': 'Bearer ' + server.ADMIN_TOKEN,
                 'Content-Type': 'application/json'}
        credentials = {'username': 'privacy.mfa.qa',
                       'password': 'fictitious-test-password-123'}
        status, body, _ = self.request('POST', '/api/admin/accounts',
            {'username': credentials['username'], 'role': 'ADMIN',
             'consultant_id': ''}, admin)
        self.assertEqual(status, 201)
        account = json.loads(body)
        self.assertEqual(self.request('POST', '/api/auth/activate',
            credentials | {'key': account['key']})[0], 200)
        headers = {'Content-Type': 'application/json',
                   'X-DSIG-Session': 'cookie',
                   'Origin': f'http://127.0.0.1:{self.port}'}
        status, body, response = self.request('POST', '/api/auth/login', credentials, headers)
        self.assertEqual(status, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
        session = headers | {'Authorization': 'Bearer session',
                              'Cookie': response['Set-Cookie'].split(';')[0]}
        status, body, response = self.request('POST', '/api/auth/mfa-setup',
            {'password': credentials['password']}, session)
        self.assertEqual(status, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
        secret = json.loads(body)['secret']
        status, body, response = self.request('GET', '/api/auth/me', headers=session)
        self.assertEqual(status, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertNotIn(secret.encode(), body)
        self.assertNotIn('qr_image', json.loads(body))
        self.assertEqual(json.loads(body)['permissions'], {})
        import time
        code = server.authentication.totp(secret, int(time.time()) // 30)
        status, body, response = self.request('POST', '/api/auth/mfa-confirm',
            {'code': code}, session)
        self.assertEqual(status, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
        recovery = json.loads(body)['recovery_codes']
        self.assertEqual(len(set(recovery)), 8)
        self.assertNotIn(secret.encode(), body)
        with closing(server.connect()) as db:
            stored = db.execute('SELECT secret FROM mfa WHERE account_id=?',
                                (account['id'],)).fetchone()[0]
            self.assertTrue(stored.startswith('fernet:'))
            self.assertEqual(server.authentication.decrypt_secret(stored), secret)
            hashes = {row[0] for row in db.execute(
                'SELECT code_hash FROM recovery_codes WHERE account_id=?',
                (account['id'],))}
            self.assertEqual(hashes, {server.accounts.digest(c) for c in recovery})
        self.assertEqual(self.request('GET', '/api/auth/me', headers=session)[0], 401)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([EnrollmentConfidentialityTests(
        'test_enrollment_and_recovery_responses_are_private')])
