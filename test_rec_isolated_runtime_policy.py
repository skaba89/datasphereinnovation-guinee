import unittest
import test_rec_isolated_docker_plan as fixtures
from rec_isolated_docker_plan import plan
from rec_isolated_runtime_policy import inspect_policy,absence_policy


class IsolatedRuntimePolicyTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.IsolatedDockerPlanTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.head=self.f.record['head']
        spec=plan(self.f.record,self.f.source,self.f.target,expected_head=self.head)['spec']
        self.cid='a'*64
        self.obj=dict(Id=self.cid,Image=spec['image_id'],Name='/'+spec['name'],
            Config=dict(User=spec['user'],Labels=spec['labels'],Volumes=None,
                        Env=['DSIG_ENV=REC','PYTHONDONTWRITEBYTECODE=1','DSIG_DB=/app/data/requests.sqlite3']),
            State=dict(Status='created',Running=False),
            HostConfig=dict(ReadonlyRootfs=True,Privileged=False,CapDrop=['ALL'],
                SecurityOpt=['no-new-privileges'],IpcMode='private',Memory=536870912,
                MemorySwap=536870912,NanoCpus=2000000000,PidsLimit=128,
                NetworkMode='none',PublishAllPorts=False,Tmpfs=spec['tmpfs']),
            NetworkSettings=dict(Networks={}),Mounts=[])

    def check(self):
        result=inspect_policy(self.f.record,self.f.source,self.f.target,self.obj,
                              expected_head=self.head,container_id=self.cid)
        self.assertFalse(result['activation_authorized'])
        self.assertFalse(result['runtime_inspected'])
        return result['status']

    def test_nominal(self):
        self.assertEqual(self.check(),'PASS')

    def test_wrong_identity(self):
        self.obj['Id']='b'*64
        self.assertEqual(self.check(),'BLOCKED')

    def test_running(self):
        self.obj['State']['Running']=True
        self.assertEqual(self.check(),'BLOCKED')

    def test_privileged(self):
        self.obj['HostConfig']['Privileged']=True
        self.assertEqual(self.check(),'BLOCKED')

    def test_host_network(self):
        self.obj['HostConfig']['NetworkMode']='host'
        self.assertEqual(self.check(),'BLOCKED')

    def test_published_port(self):
        self.obj['HostConfig']['PortBindings']={'8080/tcp':[{}]}
        self.assertEqual(self.check(),'BLOCKED')

    def test_bind_mount(self):
        self.obj['Mounts']=[{'Type':'bind','Destination':'/app/data'}]
        self.assertEqual(self.check(),'BLOCKED')

    def test_memory(self):
        self.obj['HostConfig']['Memory']=0
        self.assertEqual(self.check(),'BLOCKED')

    def test_secret(self):
        self.obj['Config']['Env'].append('DSIG_BACKUP_KEY=synthetic')
        self.assertEqual(self.check(),'BLOCKED')

    def test_absence(self):
        self.assertEqual(absence_policy(self.cid,['b'*64])['status'],'PASS')
        self.assertEqual(absence_policy(self.cid,[self.cid])['status'],'BLOCKED')
        self.assertEqual(absence_policy(self.cid,None)['status'],'BLOCKED')
        self.assertEqual(absence_policy(self.cid,['b'*64]*2)['status'],'BLOCKED')
        self.assertFalse(absence_policy(self.cid,[])['inventory_authenticated'])
