import tempfile
import unittest
from pathlib import Path
from scripts.rec_incident_state import parse_report, transition, secure_read

class IncidentValidationTests(unittest.TestCase):
    def test_bad_checks(self):
        for checks in (None, [], "bad"):
            with self.assertRaises(ValueError):
                parse_report({"checks": checks})
        for failed in (["unknown"], ["api_ready", "api_ready"], [1], "api_ready"):
            with self.assertRaises(ValueError):
                transition(None, failed, 100)

    def test_duplicate_keys_and_hardlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json"
            p.write_text('{"status":"PASS","status":"FAIL"}')
            p.chmod(0o600)
            with self.assertRaises(ValueError): secure_read(p)
            p.write_text('{}')
            import os
            os.link(p,Path(d)/"alias")
            with self.assertRaises(ValueError): secure_read(p)
