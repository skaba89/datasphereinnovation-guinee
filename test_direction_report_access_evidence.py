"""Management reporting must not disclose named CRM follow-ups to audit-only roles."""
import json
import unittest
from test_business_routes import BusinessServer

class DirectionReportAccessEvidenceTests(unittest.TestCase):
    def test_auditor_and_commercial_scope(self):
        s = BusinessServer(self)
        s.chain("report-privacy")
        with s.db() as db, db:
            db.execute("UPDATE opportunities SET company='PRIVATE-CRM-EVIDENCE', "
                       "status='QUALIFIE', followup='2026-11-20'")
        path = "/api/admin/direction/weekly-report?date=2026-11-23"
        director = s.session("DIRECTION")
        auditor = s.session("AUDITEUR")
        commercial = s.session("COMMERCIAL")
        code, raw = s.call("GET", path, session=director)
        self.assertEqual(code, 200)
        self.assertIn("PRIVATE-CRM-EVIDENCE", raw.decode())
        code, raw = s.call("GET", path, session=auditor)
        self.assertEqual(code, 200)
        data = json.loads(raw)
        self.assertEqual(data["overdue_followups"], [])
        self.assertEqual(data["overdue_followups_total"], 1)
        self.assertNotIn("PRIVATE-CRM-EVIDENCE", raw.decode())
        self.assertEqual(s.call("GET", path, session=commercial)[0], 403)
