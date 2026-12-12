import copy
import json
import subprocess
import unittest

import test_rec_promotion_plan as fixtures
from rec_live_preflight import preflight, REC, PROD, CANONICAL


class LivePreflightTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.PromotionPlanTests()
        f.setUp()
        self.manifest, self.raw = f.active, f.before
        self.canonical = self.raw
        service = json.loads(self.raw)['services']['dsig']
        self.rec = dict(Id='e'*64,Image=f.old,Config=dict(User='10001:10001',
            Env=[k+'='+v for k,v in service['environment'].items()],
            Labels={'org.opencontainers.image.revision':f.a,
                    'com.docker.compose.project':'dsig-rec',
                    'com.docker.compose.service':'dsig',
                    'com.docker.compose.project.config_files':CANONICAL,
                    'com.docker.compose.project.working_dir':'/etc/dsig-rec'}),
            State=dict(Status='running',Health=dict(Status='healthy'),StartedAt='start'),
            HostConfig=dict(ReadonlyRootfs=True,Privileged=False,CapDrop=['ALL'],
                SecurityOpt=['no-new-privileges:true'],Memory=536870912,NanoCpus=2000000000,
                PidsLimit=128,PortBindings={'8080/tcp':[{'HostIp':'127.0.0.1','HostPort':'8300'}]}),
            NetworkSettings=dict(Networks={'dsig-rec_default':{},'edge':{'Aliases':['dsig-rec']}}),
            Mounts=[dict(Destination='/app/data',Type='volume',Name='dsig-rec_dsig-data',RW=True),
                    dict(Destination='/run/dsig-clamav',Type='bind',Source='/run/clamav',RW=False)])
        self.prod=dict(Id='f'*64,State=dict(Status='created',Running=False),
                       Config=dict(Labels={'com.docker.compose.project':'dsig-prod',
                                           'com.docker.compose.service':'app'}))
        self.memory=b'4000000\n'
        self.disk=b'Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/test 99999999 100 9999900 1% /\n'
        self.sockets=b''
        self.replace=False
        self.reads=0
        self.listed=None  # None: the approved container; else one answer per listing round
        self.rounds=0

    def invoke(self,args):
        if args[1:3]==['container','inspect']:
            self.assertIn(args[3],(REC,self.prod['Id']))
            result=copy.deepcopy(self.rec if args[3]==REC else self.prod)
            if args[3]==REC:
                self.reads+=1
                if self.replace and self.reads>1:
                    result['Id']='1'*64
            return json.dumps([result]).encode()
        if args[1:6]==['container','ls','--all','--quiet','--no-trunc']:
            self.assertIn(args[6:],(['--filter','label=com.docker.compose.project=dsig-prod'],
                                    ['--filter','name=^/'+PROD+'$']))
            self.rounds+=1
            if self.listed is None:
                return self.prod['Id'].encode()+b'\n'
            answer=self.listed[min((self.rounds-1)//2,len(self.listed)-1)]
            if isinstance(answer,Exception):
                raise answer
            return answer
        if args[0]=='/usr/bin/ss':
            return self.sockets
        if args[0]=='/usr/bin/awk':
            return self.memory
        if args[0]=='/usr/bin/df':
            return self.disk
        self.fail('unexpected command')

    def check(self,key=None):
        report=preflight(self.manifest,self.raw,self.canonical,invoke=self.invoke)
        for flag in ('activation_authorized','activation_executed','startup_authorized','production_authorized'):
            self.assertIs(report[flag],False)
        if key is None:
            self.assertEqual(report['status'],'PASS')
        else:
            self.assertEqual(report['status'],'FAIL')
            self.assertFalse(report['checks'][key])
        return report

    def test_nominal(self):
        self.check()

    def test_wrong_image(self):
        self.rec['Image']='sha256:'+'1'*64
        self.check('identity')

    def test_canonical_drift(self):
        self.canonical+=b' '
        self.check('canonical_config')

    def test_unhealthy(self):
        self.rec['State']['Health']['Status']='unhealthy'
        self.check('health')

    def test_privileged(self):
        self.rec['HostConfig']['Privileged']=True
        self.check('isolation')

    def test_missing_limits(self):
        self.rec['HostConfig']['Memory']=0
        self.check('limits')

    def test_missing_edge(self):
        self.rec['NetworkSettings']['Networks'].pop('edge')
        self.check('networks')

    def test_wrong_volume(self):
        self.rec['Mounts'][0]['Name']='unexpected'
        self.check('mounts')

    def test_exposed_port(self):
        self.rec['HostConfig']['PortBindings']['8080/tcp'][0]['HostIp']='0.0.0.0'
        self.check('port')

    def test_environment_drift(self):
        self.rec['Config']['Env'][0]='DSIG_ENV=PROD'
        self.check('environment')

    def test_prod_running(self):
        self.prod['State']['Status']='running'
        self.check('candidate_prod_locked')

    def test_prod_proven_absent(self):
        self.listed=[b'']
        self.check()
        self.assertEqual(self.rounds,4)  # both listings, before and after the measurement

    def test_prod_absent_with_listener(self):
        self.listed=[b'']
        self.sockets=b'LISTEN'
        self.check('prod_port_closed')

    def test_prod_listing_failure_is_not_absence(self):
        self.listed=[subprocess.CalledProcessError(1,'docker')]
        self.check('candidate_prod_locked')
        self.listed=[b'not-an-id\n']
        self.check('candidate_prod_locked')

    def test_prod_appearing_or_disappearing_during_measurement(self):
        for self.listed in ([b'',b'f'*64+b'\n'],[b'f'*64+b'\n',b'']):
            self.rounds=0
            self.check('stable_identity')

    def test_every_prod_container_must_never_have_started(self):
        for status in ('exited','paused','restarting','dead'):
            self.prod['State']['Status']=status
            self.check('candidate_prod_locked')

    def test_reserved_name_with_foreign_labels(self):
        self.prod['Config']['Labels']={}
        self.check('candidate_prod_locked')

    def test_prod_listener(self):
        self.sockets=b'LISTEN'
        self.check('prod_port_closed')

    def test_low_memory(self):
        self.memory=b'1000'
        self.check('resources')

    def test_container_replaced(self):
        self.replace=True
        self.check('stable_identity')
