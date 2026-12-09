import json
import unittest
from release_evidence import evaluate, template, unique_pairs

class ReleaseEvidenceInputTests(unittest.TestCase):
    def test_duplicate_keys_rejected_at_any_depth(self):
        for raw in ('{"schema":2,"schema":2}', '{"checks":{"a":{"status":"FAIL","status":"PASS"}}}'):
            with self.assertRaises(ValueError):
                json.loads(raw,object_pairs_hook=unique_pairs)

    def test_invalid_revision_fails_closed(self):
        report=evaluate(template("invalid"),"invalid")
        self.assertEqual(report["status"],"NO_GO")
        self.assertEqual(report["declared_pass_count"],0)
        self.assertFalse(report["production_authorized"])
