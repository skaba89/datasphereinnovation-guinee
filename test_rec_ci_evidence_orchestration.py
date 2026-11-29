import hashlib
import json
import unittest
import test_rec_ci_artifact_download as transport
import test_rec_ci_run_verification as metadata
from rec_ci_evidence_orchestration import review


class EvidenceOrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.f=transport.ArtifactDownloadTests()
        self.f.setUp()
        m=metadata.CIRunVerificationTests()
        m.setUp()
        self.m=m
        m.artifact.update(digest='sha256:'+hashlib.sha256(self.f.raw).hexdigest(),
                          size_in_bytes=len(self.f.raw))
        self.metadata=[(200,[],json.dumps(x).encode()) for x in (
            m.run,m.jobs,dict(total_count=1,artifacts=[m.artifact]),m.run)]
        self.f.responses=self.metadata+self.f.responses+self.metadata

    def check(self,**kwargs):
        return review(self.f.token,**(dict(commit=self.m.commit,run_id=123,attempt=1,
                      connection_factory=self.f.factory)|kwargs))

    def test_complete_chain(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertTrue(r['artifact_bytes_verified'])
        for key in ('metadata_authenticated','provenance_authenticated',
                    'vps_image_equivalence_verified','operational_permit'):
            self.assertIs(r[key],False)
        self.assertEqual(len(self.f.calls),10)
        self.assertNotIn(self.f.token,json.dumps(r))

    def test_invalid_metadata_stops_download(self):
        self.f.responses[0]=(403,[],b'')
        self.assertEqual(self.check()['status'],'BLOCKED')
        self.assertEqual(len(self.f.calls),1)

    def test_modified_archive_stops_recheck(self):
        raw=self.f.raw
        self.f.responses[5]=(200,[],bytes([raw[0]^1])+raw[1:])
        self.assertEqual(self.check()['status'],'BLOCKED')
        self.assertEqual(len(self.f.calls),6)

    def test_artifact_replaced_during_review(self):
        changed=self.m.artifact|{'id':46}
        self.f.responses[8]=(200,[],json.dumps(dict(total_count=1,artifacts=[changed])).encode())
        r=self.check()
        self.assertEqual(r['status'],'BLOCKED')
        self.assertFalse(r['checks']['stable_evidence'])

    def test_invalid_identity_no_requests(self):
        self.assertEqual(self.check(attempt=True)['status'],'BLOCKED')
        self.assertEqual(self.f.calls,[])
