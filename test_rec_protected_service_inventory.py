import copy
import json
import unittest
from rec_protected_service_inventory import observe,compare
from rec_live_preflight import REC


class ProtectedInventoryTests(unittest.TestCase):
    def setUp(self):
        self.rec='a'*64
        self.other='b'*64
        self.new='c'*64
        self.calls=[]
        self.objects={cid:dict(Id=cid,Name=name,Image='sha256:'+'d'*64,
            Config={'Labels':labels,'Env':['SECRET=synthetic']},
            State=dict(StartedAt='2026-01-01T00:00:00Z',Status='running',Running=True),
            RestartCount=0,NetworkSettings={'Networks':{}},Mounts=[],
            HostConfig={'PortBindings':{}}) for cid,name,labels in (
                (self.rec,'/'+REC,{'com.docker.compose.project':'dsig-rec','com.docker.compose.service':'dsig'}),
                (self.other,'/other',{}))}
    def invoke(self,args):
        self.calls.append(args)
        if args[1:3]==['container','ls']:
            return ('\n'.join(self.objects)+'\n').encode()
        if args[1:3]==['container','inspect']:
            return json.dumps([self.objects[args[-1]]]).encode()
        self.fail('non-read-only command')

    def baseline(self):
        r=observe(self.rec,invoke=self.invoke)
        self.assertEqual(r['status'],'PASS')
        self.assertNotIn('SECRET',json.dumps(r))
        return r['snapshot']

    def test_nominal_replacement(self):
        before=self.baseline()
        self.objects[self.new]=self.objects.pop(self.rec)
        self.objects[self.new]['Id']=self.new
        after=observe(self.new,invoke=self.invoke)['snapshot']
        result=compare(before,after,expected_old=self.rec,expected_new=self.new)
        self.assertEqual(result['status'],'PASS')
        self.assertFalse(result['operational_permit'])

    def test_other_restart(self):
        before=self.baseline()
        self.objects[self.other]['RestartCount']=1
        after=self.baseline()
        self.assertEqual(compare(before,after,expected_old=self.rec,expected_new=self.rec)['status'],'BLOCKED')

    def test_other_network_change(self):
        before=self.baseline()
        self.objects[self.other]['NetworkSettings']['Networks']={'unexpected':{}}
        self.assertEqual(compare(before,self.baseline(),expected_old=self.rec,expected_new=self.rec)['status'],'BLOCKED')

    def test_other_removed(self):
        before=self.baseline()
        del self.objects[self.other]
        self.assertEqual(compare(before,self.baseline(),expected_old=self.rec,expected_new=self.rec)['status'],'BLOCKED')

    def test_wrong_rec_identity(self):
        self.assertEqual(observe(self.other,invoke=self.invoke)['status'],'BLOCKED')

    def test_unstable_inventory(self):
        count=0
        def unstable(args):
            nonlocal count
            if args[1:3]==['container','ls']:
                count+=1
                if count==2:
                    return (self.rec+'\n').encode()
            return self.invoke(args)
        self.assertEqual(observe(self.rec,invoke=unstable)['status'],'BLOCKED')

    def mount_fixture(self):
        return [dict(Type='bind',Source='/synthetic/a',Destination='/a',RW=False),
                dict(Type='volume',Name='synthetic',Source='/synthetic/b',Destination='/b',RW=True)]

    def test_mount_order_stable_during_observe(self):
        self.objects[self.other]['Mounts']=self.mount_fixture()
        def alternating(args):
            if args[1:3]==['container','inspect'] and args[-1]==self.other:
                self.objects[self.other]['Mounts'].reverse()
            return self.invoke(args)
        result=observe(self.rec,invoke=alternating)
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['snapshot'],self.baseline())
        self.assertNotIn('/synthetic/',json.dumps(result))

    def test_real_mount_changes_blocked(self):
        for change in ('add','remove','duplicate','Source','Destination','RW','Type'):
            with self.subTest(change=change):
                self.objects[self.other]['Mounts']=self.mount_fixture()
                before=self.baseline()
                mounts=self.objects[self.other]['Mounts']
                if change=='add':
                    mounts.append(dict(Type='bind',Source='/c',Destination='/c',RW=False))
                elif change=='remove':
                    mounts.pop()
                elif change=='duplicate':
                    mounts.append(copy.deepcopy(mounts[0]))
                else:
                    mounts[0][change]=not mounts[0][change] if change=='RW' else 'changed'
                self.assertEqual(compare(before,self.baseline(),expected_old=self.rec,
                                         expected_new=self.rec)['status'],'BLOCKED')

    def test_port_and_image_changes_blocked(self):
        before=self.baseline()
        self.objects[self.other]['HostConfig']['PortBindings']={'80/tcp':[{'HostPort':'8080'}]}
        self.assertEqual(compare(before,self.baseline(),expected_old=self.rec,
                                 expected_new=self.rec)['status'],'BLOCKED')
        before=self.baseline()
        self.objects[self.other]['Image']='sha256:'+'e'*64
        self.assertEqual(compare(before,self.baseline(),expected_old=self.rec,
                                 expected_new=self.rec)['status'],'BLOCKED')

    def test_invalid_mounts_blocked(self):
        for mounts in (None,{},['invalid']):
            with self.subTest(mounts=mounts):
                self.objects[self.other]['Mounts']=mounts
                self.assertEqual(observe(self.rec,invoke=self.invoke)['status'],'BLOCKED')
