import unittest
from rec_image_artifact_metadata import review
import test_rec_ci_run_verification as fixtures

class ImageArtifactTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.CIRunVerificationTests()
        f.setUp()
        self.f=f
        docker=next(j for j in f.jobs['jobs'] if j['name']=='docker-smoke')
        docker['steps'] += [dict(name=n,status='completed',conclusion='success') for n in
            ('Export qualified immutable REC candidate image','Preserve immutable REC candidate image')]
        self.artifact=f.artifact|dict(id=46,name='dsig-rec-image-123-1',size_in_bytes=50000000)
    def check(self):
        return review(self.f.run,self.f.jobs,self.f.artifact,self.artifact,
                      commit=self.f.commit,run_id=123,attempt=1)
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
        self.assertFalse(self.check()['operational_permit'])
    def test_expired(self):
        self.artifact['expired']=True
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_wrong_attempt(self):
        self.artifact['name']='dsig-rec-image-123-2'
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_skipped_export(self):
        docker=next(j for j in self.f.jobs['jobs'] if j['name']=='docker-smoke')
        docker['steps'][-1]['conclusion']='skipped'
        self.assertEqual(self.check()['status'],'BLOCKED')
