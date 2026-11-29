import json
import unittest
from rec_historical_image_inventory import observe,compare

class HistoricalImageTests(unittest.TestCase):
    def setUp(self):
        self.old='sha256:'+'a'*64
        self.new='sha256:'+'b'*64
        self.objects={self.old:dict(Id=self.old,RepoTags=['history:stable'],Config={'Env':['SECRET=synthetic']})}
    def invoke(self,args):
        if args[1:3]==['image','ls']:
            return ('\n'.join(self.objects)+'\n').encode()
        if args[1:3]==['image','inspect']:
            return json.dumps([self.objects[args[-1]]]).encode()
        self.fail('unexpected command')
    def sample(self):
        r=observe(invoke=self.invoke)
        self.assertEqual(r['status'],'PASS')
        self.assertNotIn('SECRET',json.dumps(r))
        return r['images']
    def add(self):
        self.objects[self.new]=dict(Id=self.new,RepoTags=None)
    def test_candidate_only(self):
        before=self.sample()
        self.add()
        self.assertEqual(compare(before,self.sample(),candidate=self.new)['status'],'PASS')
    def test_historical_tag_change(self):
        before=self.sample()
        self.add()
        self.objects[self.old]['RepoTags']=[]
        self.assertEqual(compare(before,self.sample(),candidate=self.new)['status'],'BLOCKED')
    def test_removed_image(self):
        before=self.sample()
        self.add()
        del self.objects[self.old]
        self.assertEqual(compare(before,self.sample(),candidate=self.new)['status'],'BLOCKED')
    def test_existing_candidate(self):
        before=self.sample()
        self.assertEqual(compare(before,before,candidate=self.old)['status'],'BLOCKED')
    def test_invalid_inspection(self):
        self.objects[self.old]['Id']=self.new
        self.assertEqual(observe(invoke=self.invoke)['status'],'BLOCKED')
