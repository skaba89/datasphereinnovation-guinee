"""Institutional readiness cannot be inferred from incomplete or stale declarations."""
from datetime import datetime, timezone
import unittest
import release_evidence as evidence

class InstitutionalEvidenceTests(unittest.TestCase):
    def test_exact_revision_and_human_review(self):
        sha = "a" * 40
        now = datetime(2026, 12, 7, tzinfo=timezone.utc)
        record = evidence.template(sha)
        for item in record["checks"].values():
            item.update(status="PASS", date_utc="2026-12-06T00:00:00Z",
                        reviewer="Synthetic QA", evidence_ref="synthetic-reference")
        result = evidence.evaluate(record, sha, now)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertFalse(result["production_authorized"])
        record["checks"]["human_decision"]["commit"] = "b" * 40
        self.assertEqual(evidence.evaluate(record, sha, now)["status"], "NO_GO")
        record["checks"]["human_decision"]["commit"] = sha
        record["checks"]["independent_security_review"]["date_utc"] = "2026-12-08T00:00:00Z"
        self.assertEqual(evidence.evaluate(record, sha, now)["status"], "NO_GO")
