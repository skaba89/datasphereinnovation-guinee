"""Additional fail-closed regression cases for the existing REC qualification."""
import unittest
from unittest.mock import patch
import rec_consolidated_qualification as q

class QualificationNegativeEvidenceTests(unittest.TestCase):
    def test_incomplete_business_evidence_never_runs_security(self):
        report = dict.fromkeys(q.BUSINESS_KEYS, True)
        report.update(status="PASS", production_authorized=False, activation_executed=False)
        report.pop("sqlite_integrity")
        with patch.dict("os.environ", {"DSIG_ENV": "REC"}):
            with patch.object(q, "security") as unused:
                result = q.qualify(business_probe=lambda **kw: report, security_probe=unused)
                unused.assert_not_called()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["production_authorized"])

    def test_skipped_security_case_blocks_qualification(self):
        report = dict.fromkeys(q.BUSINESS_KEYS, True)
        report.update(status="PASS", production_authorized=False, activation_executed=False)
        with patch.dict("os.environ", {"DSIG_ENV": "REC"}):
            result = q.qualify(business_probe=lambda **kw: report,
                               security_probe=lambda: dict(tests=q.SECURITY_COUNT, success=True,
                                                           skipped=1, expected_failures=0))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["operational_permit"])
