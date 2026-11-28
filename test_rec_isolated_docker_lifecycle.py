import copy
import json
import subprocess
import unittest

import test_rec_isolated_runtime_policy as fixtures
from rec_isolated_docker_lifecycle import execute
from rec_isolated_docker_executor import PROBE


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.IsolatedRuntimePolicyTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.obj=copy.deepcopy(self.f.obj)
        self.obj['Config'].update(Entrypoint=['/usr/local/bin/python'],Cmd=['-I','-B','-c',PROBE])
        self.obj['HostConfig']['RestartPolicy']={'Name':'no'}
        self.existing='e'*64
        self.ids=[self.existing]
        self.calls=[]
        self.bad_create=False
        self.bad_owner=False
        self.timeout=False
        self.fail_cleanup=False

    def invoke(self,args):
        self.calls.append(args)
        if args[1:3]==['image','inspect']:
            return json.dumps([dict(Id=self.obj['Image'],Config=dict(Labels={
                'org.opencontainers.image.revision':self.f.f.target['release_id']},Volumes=None))]).encode()
        if args[1:3]==['container','ls']:
            return ('\n'.join(self.ids)+'\n').encode()
        if args[1:3]==['container','create']:
            if self.bad_create:
                return self.existing.encode()
            self.ids.append(self.f.cid)
            label=next(a for a in args if a.startswith('com.dsig.invocation='))
            self.obj['Config']['Labels']['com.dsig.invocation']=label.split('=',1)[1] if not self.bad_owner else 'wrong'
            return self.f.cid.encode()
        if args[1:3]==['container','inspect']:
            self.assertEqual(args[-1],self.f.cid)
            return json.dumps([self.obj]).encode()
        if args[1:3]==['container','start']:
            self.assertEqual(args[-1],self.f.cid)
            if self.timeout:
                raise subprocess.TimeoutExpired(args,30)
            self.obj['State']=dict(Status='exited',Running=False,ExitCode=0)
            return b'{"status":"PASS","synthetic_sqlite":true}'
        if args[1:3]==['container','rm']:
            self.assertEqual(args[-1],self.f.cid)
            if self.fail_cleanup:
                raise OSError('synthetic')
            self.ids.remove(self.f.cid)
            return b''
        self.fail('unexpected command')

    def run_lifecycle(self):
        f=self.f.f
        result=execute(f.record,f.source,f.target,expected_head=self.f.head,invoke=self.invoke)
        self.assertFalse(result['activation_authorized'])
        self.assertFalse(result['operational_permit'])
        self.assertIn(self.existing,self.ids)
        return result

    def test_nominal(self):
        result=self.run_lifecycle()
        self.assertEqual(result['status'],'PASS')
        self.assertTrue(result['cleanup_independently_verified'])
        self.assertFalse(result['manual_review_required'])
        self.assertEqual(self.ids,[self.existing])
        ops=[a[2] for a in self.calls if a[1]=='container']
        self.assertLess(ops.index('inspect'),ops.index('start'))

    def test_privileged_refused_before_start(self):
        self.obj['HostConfig']['Privileged']=True
        result=self.run_lifecycle()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertTrue(result['cleanup_independently_verified'])
        self.assertFalse(any(a[1:3]==['container','start'] for a in self.calls))

    def test_existing_id_never_removed(self):
        self.bad_create=True
        result=self.run_lifecycle()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertTrue(result['manual_review_required'])
        self.assertFalse(any(a[1:3]==['container','rm'] for a in self.calls))

    def test_wrong_ownership_never_removed(self):
        self.bad_owner=True
        result=self.run_lifecycle()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertFalse(any(a[1:3]==['container','rm'] for a in self.calls))

    def test_timeout_scoped_cleanup(self):
        self.timeout=True
        result=self.run_lifecycle()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertTrue(result['cleanup_independently_verified'])

    def test_cleanup_failure(self):
        self.fail_cleanup=True
        result=self.run_lifecycle()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertTrue(result['manual_review_required'])

    def test_wrong_entrypoint(self):
        self.obj['Config']['Entrypoint']=['unexpected']
        result=self.run_lifecycle()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertFalse(any(a[1:3]==['container','start'] for a in self.calls))
