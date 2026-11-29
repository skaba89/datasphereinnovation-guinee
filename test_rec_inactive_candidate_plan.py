import json
import unittest
from unittest.mock import Mock,patch
from rec_inactive_candidate_plan import review

class CandidatePlanTests(unittest.TestCase):
    def setUp(self):
        self.r=Mock()
        self.source=dict(release_id='a'*40,image_id='sha256:'+'b'*64)
        self.target=dict(release_id='c'*40,image_id='sha256:'+'d'*64)
        self.old=json.dumps({'services':{'dsig':{'image':self.source['image_id'],'read_only':True}}}).encode()
        self.new=json.dumps({'services':{'dsig':{'image':self.target['image_id'],'read_only':True}}}).encode()
        self.r.active.return_value=({'active_release':self.source['release_id']},b'pointer')
        self.r.inventory.return_value=[{'release_id':self.source['release_id']}]
        self.r.release.return_value=(self.source,self.old)
        p=patch('rec_inactive_candidate_plan.manifest_config')
        p.start()
        self.addCleanup(p.stop)
    def test_nominal(self):
        result=review(self.r,self.target,self.new)
        self.assertEqual(result['status'],'PASS')
        self.assertFalse(result['registry_modified'])
    def test_existing(self):
        self.r.inventory.return_value.append({'release_id':self.target['release_id']})
        self.assertEqual(review(self.r,self.target,self.new)['status'],'BLOCKED')
    def test_config_change(self):
        raw=self.new.replace(b'true',b'false')
        self.assertEqual(review(self.r,self.target,raw)['status'],'BLOCKED')
    def test_pointer_change(self):
        self.r.active.side_effect=[({'active_release':self.source['release_id']},b'pointer'),({},b'changed')]
        self.assertEqual(review(self.r,self.target,self.new)['status'],'BLOCKED')
