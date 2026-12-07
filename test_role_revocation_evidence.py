"""Verify immediate access loss for a previously authorized session."""
import unittest
from test_business_routes import BusinessServer

class RoleRevocationEvidenceTests(unittest.TestCase):
    def test_role_change_blocks_financial_and_direction_reads(self):
        s = BusinessServer(self)
        s.chain("role-evidence")
        token = s.session("DIRECTION")
        paths = ("/api/admin/billing/receivables", "/api/admin/direction/weekly-report")
        for path in paths:
            self.assertEqual(s.call("GET", path, session=token)[0], 200)
        with s.db() as db, db:
            db.execute("UPDATE accounts SET role='RH' WHERE id='DIRECTION'")
        before = s.fingerprint()
        for path in paths:
            self.assertEqual(s.call("GET", path, session=token)[0], 403)
        self.assertEqual(s.fingerprint(), before)
