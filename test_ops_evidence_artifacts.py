import hashlib
import unittest
from ops_campaign_evidence import WAVES
from ops_evidence_artifacts import verify

class ArtifactTests(unittest.TestCase):
    def test_bound_and_tampered(self):
        commit="a"*40
        raw=b"synthetic evidence"
        records={w:dict(commit=commit,status="NOT_RUN",evidence_sha256="") for w in WAVES}
        records["V241"].update(status="PASS",evidence_sha256=hashlib.sha256(raw).hexdigest())
        result=verify(records,commit,{"V241":raw})
        self.assertTrue(result["artifact_digests_verified"])
        self.assertFalse(result["evidence_authenticated"])
        self.assertFalse(result["production_authorized"])
        self.assertEqual(result["status"],"NO_GO")
        for artifacts in ({},{"V241":raw+b"x"},{"V241":raw,"V242":raw}):
            with self.assertRaises(ValueError): verify(records,commit,artifacts)
