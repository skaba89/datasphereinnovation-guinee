"""P05: actual account schema and policy on in-memory fictitious data only."""
import json
import sqlite3
import unittest

import accounts
import business_admin_preparation as preparation


class NamedAdminPreparationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        accounts.schema(self.db)

    def fixture_account(self, account_id, *, role='ADMIN', enabled=True, active=True, mfa=True):
        self.db.execute('INSERT INTO accounts(id,username,role,key_hash,enabled) VALUES(?,?,?,?,?)',
                        (account_id, 'fixture-' + account_id, role, 'test-hash-' + account_id, int(enabled)))
        if active:
            self.db.execute('INSERT INTO credentials VALUES(?,?,?)', (account_id, 'salt-fixture', 'verifier-fixture'))
        if mfa:
            self.db.execute('INSERT INTO mfa(account_id,secret,enabled) VALUES(?,?,1)', (account_id, 'mfa-fixture'))

    def test_two_independent_prepared_accounts_not_a_login_proof(self):
        self.fixture_account('a')
        self.fixture_account('b')
        report = preparation.inspect(self.db)
        self.assertEqual(report['status'], 'READY_FOR_HUMAN_REVIEW')
        self.assertEqual(report['counts']['activated_mfa_admins'], 2)
        self.assertFalse(report['human_login_verified'])
        self.assertFalse(report['production_authorized'])
        self.assertNotIn('fixture-', json.dumps(report))

    def test_incomplete_or_other_role_accounts_do_not_count(self):
        self.fixture_account('a')
        self.fixture_account('b', active=False)
        self.fixture_account('c', mfa=False)
        self.fixture_account('d', role='DIRECTION')
        self.fixture_account('e', enabled=False)
        self.fixture_account('f')
        self.db.execute('INSERT INTO archived_accounts(account_id) VALUES(?)', ('f',))
        report = preparation.inspect(self.db)
        self.assertEqual(report['counts'], {'enabled_admins': 3, 'activated_admins': 2, 'activated_mfa_admins': 1})
        self.assertEqual(report['status'], 'BLOCKED')

    def test_fail_closed_missing_schema(self):
        with sqlite3.connect(':memory:') as missing:
            report = preparation.inspect(missing)
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertIsNone(report['counts'])

    def test_existing_last_operational_admin_guard_and_mfa_policy(self):
        self.fixture_account('a')
        self.fixture_account('b', mfa=False)
        self.assertTrue(accounts.admin_protected(self.db, 'a'))
        self.assertEqual(accounts.effective_permissions('ADMIN', False), {})
        self.db.execute('INSERT INTO mfa(account_id,secret,enabled) VALUES(?,?,1)', ('b', 'mfa-fixture'))
        self.assertFalse(accounts.admin_protected(self.db, 'a'))
        self.assertTrue(accounts.effective_permissions('ADMIN', True))
        self.assertFalse(accounts.allowed('DIRECTION', 'accounts', 'POST'))

    def test_report_performs_no_writes(self):
        self.fixture_account('a')
        before = self.db.total_changes
        preparation.inspect(self.db)
        self.assertEqual(before, self.db.total_changes)


if __name__ == '__main__':
    unittest.main()
