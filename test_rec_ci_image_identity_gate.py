import json
import unittest
from unittest.mock import patch
from rec_ci_image_identity_gate import review

class ImageIdentityGateTests(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.image='sha256:'+'b'*64
        self.manifest=dict(git_commit=self.commit,image_id=self.image,qualification={'ci_run_id':123})
        self.ci=dict(status='PASS',scope='ci_evidence_chain_review',
            checks=dict(metadata=True,archive=True,stable_evidence=True),
            metadata_authenticated=True,artifact_bytes_verified=True,git_commit=self.commit,
            run_id=123,run_attempt=1,artifact_id=45,archive_sha256='sha256:'+'c'*64,
            report_sha256='d'*64,ci_image_id=self.image,operational_permit=False,
            production_authorized=False,activation_executed=False)
        self.local=dict(status='PASS',git_commit=self.commit,image_id=self.image,
            qualification_local=True,ci_local=False,revision_required=True,production_authorized=False,
            checks=dict.fromkeys(('source_manifest','immutable_reference','image_identity','content_matches','revision'),'PASS'))
        self.obj=dict(Id=self.image,Config=dict(User='10001:10001',Volumes=None,
            Labels={'org.opencontainers.image.revision':self.commit}))
        self.calls=[]
        p=patch('rec_ci_image_identity_gate.manifest_config')
        p.start()
        self.addCleanup(p.stop)

    def invoke(self,args):
        self.calls.append(args)
        return json.dumps([self.obj]).encode()

    def check(self,invoke=None):
        return review(self.manifest,b'{}',self.ci,self.local,invoke=invoke or self.invoke)

    def test_exact_identity(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertTrue(r['image_identity_matches'])
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['provenance_authenticated'])
        self.assertEqual(len(self.calls),2)

    def test_same_commit_different_image(self):
        self.ci['ci_image_id']='sha256:'+'e'*64
        self.assertEqual(self.check()['status'],'BLOCKED')
        self.assertEqual(self.calls,[])

    def test_untrusted_metadata(self):
        self.ci['metadata_authenticated']=False
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_wrong_run(self):
        self.ci['run_id']=124
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_local_report_failed(self):
        self.local['checks']['content_matches']='FAIL'
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_test_only_image(self):
        self.obj['Config']['Labels']['com.dsig.image.role']='test-only'
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_changed_inspection(self):
        def unstable(args):
            if self.calls:
                self.obj['Config']['Labels']['extra']='changed'
            return self.invoke(args)
        self.assertEqual(self.check(unstable)['status'],'BLOCKED')

    def test_missing_revision(self):
        self.obj['Config']['Labels']={}
        self.assertEqual(self.check()['status'],'BLOCKED')
