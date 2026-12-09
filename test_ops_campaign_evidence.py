import unittest
from ops_campaign_evidence import evaluate,WAVES

class CampaignEvidenceTests(unittest.TestCase):
    def test_gate_never_authorizes(self):
        sha="a"*40
        records={w:dict(commit=sha,status="PASS",evidence_sha256="b"*64) for w in WAVES}
        self.assertEqual(evaluate(records,sha)["status"],"REVIEW_REQUIRED")
        self.assertFalse(evaluate(records,sha)["production_authorized"])
        records["V245"]["status"]="NOT_RUN"
        self.assertEqual(evaluate(records,sha)["blockers"],["V245"])
        records["V245"]["status"]="COMPLETED"
        with self.assertRaises(ValueError): evaluate(records,sha)
