import json
import unittest
from rec_protected_docker_resources import observe,compare,REC_VOLUME

class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.old='a'*64
        self.new='b'*64
        self.other='c'*64
        self.volumes={n:dict(Name=n,Driver='local',Mountpoint='/private/'+n,Options=None)
                      for n in (REC_VOLUME,'other-data')}
        self.networks={k*64:dict(Id=k*64,Name=name,Driver='bridge',
            Containers={self.old:{'EndpointID':'old'},self.other:{'EndpointID':'protected'}})
            for k,name in (('d','edge'),('e','dsig-rec_default'))}
        self.calls=[]

    def invoke(self,args):
        self.calls.append(args)
        table={'volume':self.volumes,'network':self.networks}[args[1]]
        if args[2]=='ls':
            return ('\n'.join(table)+'\n').encode()
        if args[2]=='inspect':
            return json.dumps([table[args[-1]]]).encode()
        self.fail('unexpected mutation')

    def sample(self,cid=None):
        r=observe(cid or self.old,invoke=self.invoke)
        self.assertEqual(r['status'],'PASS')
        self.assertNotIn('/private/',json.dumps(r))
        return r['snapshot']

    def test_rec_endpoint_replacement(self):
        before=self.sample()
        for obj in self.networks.values():
            del obj['Containers'][self.old]
            obj['Containers'][self.new]={'EndpointID':'new'}
        result=compare(before,self.sample(self.new),expected_old=self.old,expected_new=self.new)
        self.assertEqual(result['status'],'PASS')
        self.assertFalse(result['operational_permit'])

    def test_volume_change(self):
        before=self.sample()
        self.volumes['other-data']['Options']={'device':'changed'}
        self.assertEqual(compare(before,self.sample(),expected_old=self.old,expected_new=self.old)['status'],'BLOCKED')

    def test_volume_removed(self):
        before=self.sample()
        del self.volumes['other-data']
        self.assertEqual(compare(before,self.sample(),expected_old=self.old,expected_new=self.old)['status'],'BLOCKED')

    def test_rec_volume_missing(self):
        del self.volumes[REC_VOLUME]
        self.assertEqual(observe(self.old,invoke=self.invoke)['status'],'BLOCKED')

    def test_protected_endpoint_change(self):
        before=self.sample()
        self.networks['d'*64]['Containers'][self.other]['EndpointID']='changed'
        self.assertEqual(compare(before,self.sample(),expected_old=self.old,expected_new=self.old)['status'],'BLOCKED')

    def test_network_definition_change(self):
        before=self.sample()
        self.networks['d'*64]['Driver']='other'
        self.assertEqual(compare(before,self.sample(),expected_old=self.old,expected_new=self.old)['status'],'BLOCKED')

    def test_missing_rec_endpoint(self):
        del self.networks['d'*64]['Containers'][self.old]
        self.assertEqual(observe(self.old,invoke=self.invoke)['status'],'BLOCKED')

    def test_unexpected_rec_network(self):
        self.networks['f'*64]=dict(Id='f'*64,Name='unexpected',Containers={self.old:{}})
        self.assertEqual(observe(self.old,invoke=self.invoke)['status'],'BLOCKED')

    def test_unstable_inventory(self):
        count=0
        def unstable(args):
            nonlocal count
            if args[1:3]==['volume','ls']:
                count+=1
                if count==2:
                    return (REC_VOLUME+'\n').encode()
            return self.invoke(args)
        self.assertEqual(observe(self.old,invoke=unstable)['status'],'BLOCKED')
