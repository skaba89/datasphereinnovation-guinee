import unittest
import copy
from rec_ci_run_verification import verify,JOBS,STEPS,REPOSITORY

class CIRunVerificationTests(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.run=dict(id=123,run_attempt=1,head_sha=self.commit,path='.github/workflows/ci.yml',
            repository={'full_name':REPOSITORY},head_repository={'full_name':REPOSITORY},
            event='push',head_branch='main',status='completed',conclusion='success')
        self.jobs=dict(total_count=5,jobs=[dict(id=i+1,name=name,run_id=123,run_attempt=1,
            head_sha=self.commit,status='completed',conclusion='success',
            steps=[dict(name=s,status='completed',conclusion='success') for s in STEPS])
            for i,name in enumerate(sorted(JOBS))])
        self.artifact=dict(id=45,name='dsig-rec-qualification-123-1',expired=False,
            digest='sha256:'+'b'*64,size_in_bytes=2048,
            workflow_run=dict(id=123,head_sha=self.commit,head_branch='main'))

    def check(self):
        return verify(self.run,self.jobs,self.artifact,commit=self.commit,run_id=123,attempt=1)

    def test_nominal_no_authentication_claim(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['provenance_authenticated'])
        self.assertFalse(r['operational_permit'])

    def test_pr_and_wrong_commit(self):
        for key,value in [('event','pull_request'),('head_sha','c'*40),('head_branch','other')]:
            with self.subTest(key=key):
                original=self.run.copy()
                self.run[key]=value
                self.assertEqual(self.check()['status'],'BLOCKED')
                self.run=original

    def test_wrong_attempt(self):
        self.jobs['jobs'][0]['run_attempt']=2
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_job_missing_or_duplicate(self):
        self.jobs['jobs'][0]['name']=self.jobs['jobs'][1]['name']
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_skipped_step(self):
        docker=next(j for j in self.jobs['jobs'] if j['name']=='docker-smoke')
        docker['steps'][0]['conclusion']='skipped'
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_expired_or_wrong_artifact(self):
        for key,value in [('expired',True),('name','other'),('digest','invalid')]:
            with self.subTest(key=key):
                old=self.artifact.copy()
                self.artifact[key]=value
                self.assertEqual(self.check()['status'],'BLOCKED')
                self.artifact=old

    def test_run_failure(self):
        self.run['conclusion']='failure'
        self.assertEqual(self.check()['status'],'BLOCKED')
