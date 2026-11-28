import json
import subprocess
import unittest

import test_rec_isolated_docker_plan as fixtures
from rec_isolated_docker_executor import execute,PROBE
from rec_live_preflight import DOCKER


class IsolatedExecutorTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.IsolatedDockerPlanTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.calls=[]
        self.image=dict(Id=self.f.target['image_id'],Config=dict(Labels={
            'org.opencontainers.image.revision':self.f.target['release_id']},Volumes=None))
        self.result=dict(status='PASS',synthetic_sqlite=True)
        self.fail_run=False

    def invoke(self,args):
        self.calls.append(args)
        if args[1:3]==['image','inspect']:
            return json.dumps([self.image]).encode()
        if args[1]=='run':
            if self.fail_run:
                raise subprocess.TimeoutExpired(args,30)
            return json.dumps(self.result).encode()
        self.fail('unexpected Docker operation')

    def run_executor(self,**kwargs):
        result=execute(self.f.record,self.f.source,self.f.target,
            expected_head=kwargs.get('head',self.f.record['head']),invoke=self.invoke)
        for flag in ('activation_authorized','activation_executed','startup_authorized',
                     'production_authorized','operational_permit','cleanup_independently_verified'):
            self.assertFalse(result[flag])
        return result

    def test_nominal_restricted_command(self):
        self.assertEqual(self.run_executor()['status'],'PASS')
        args=self.calls[-1]
        for option in ('--rm','--pull=never','--network=none','--read-only',
                       '--user=10001:10001','--cap-drop=ALL','--security-opt=no-new-privileges',
                       '--memory=512m','--memory-swap=512m','--cpus=2','--pids-limit=128',
                       '--ipc=private','--no-healthcheck','--entrypoint=/usr/local/bin/python'):
            self.assertIn(option,args)
        for option in ('--privileged','--mount','--volume','-v','-p','--publish','--env-file'):
            self.assertNotIn(option,args)
        self.assertEqual(args[-5:],[self.f.target['image_id'],'-I','-B','-c',PROBE])

    def test_wrong_revision(self):
        self.image['Config']['Labels']['org.opencontainers.image.revision']='0'*40
        self.assertEqual(self.run_executor()['status'],'BLOCKED')
        self.assertEqual(len(self.calls),1)

    def test_test_only_image(self):
        self.image['Config']['Labels']['com.dsig.image.role']='test-only'
        self.assertEqual(self.run_executor()['status'],'BLOCKED')
        self.assertEqual(len(self.calls),1)

    def test_implicit_volume_rejected(self):
        self.image['Config']['Volumes']={'/data':{}}
        self.assertEqual(self.run_executor()['status'],'BLOCKED')
        self.assertEqual(len(self.calls),1)

    def test_wrong_image_id(self):
        self.image['Id']='sha256:'+'0'*64
        self.assertEqual(self.run_executor()['status'],'BLOCKED')

    def test_stale_head(self):
        self.assertEqual(self.run_executor(head='0'*64)['status'],'BLOCKED')
        self.assertEqual(self.calls,[])

    def test_probe_failed(self):
        self.result['synthetic_sqlite']=False
        self.assertEqual(self.run_executor()['status'],'BLOCKED')

    def test_timeout(self):
        self.fail_run=True
        self.assertEqual(self.run_executor()['status'],'BLOCKED')
