import unittest
from datetime import datetime, timezone
from release_evidence import GATES, evaluate, summarize, template

class EvidenceSummaryTests(unittest.TestCase):
    def test_summary_separates_declared_and_missing(self):
        sha = "a" * 40
        record = template(sha)
        record["checks"][GATES[0]].update(status="PASS", date_utc="2026-12-01T00:00:00Z",
                                         reviewer="QA", evidence_ref="synthetic")
        record["checks"][GATES[1]]["status"] = "FAIL"
        record["checks"][GATES[2]]["commit"] = "b" * 40
        summary = summarize(evaluate(record, sha, datetime(2026, 12, 7, tzinfo=timezone.utc)))
        self.assertEqual(summary["counts"], dict(DECLARED_PASS=1, FAIL=1, NOT_RUN=22, INVALID=1))
        self.assertEqual(len(summary["blocking_checks"]), 24)
        self.assertEqual(summary["status"], "NO_GO")
        self.assertFalse(summary["production_authorized"])
        self.assertFalse(summary["evidence_authenticated"])
        self.assertNotIn("synthetic", str(summary))
