import json
import unittest
from unittest.mock import Mock
from rec_operational_local_image_review import review

class LocalImageReviewTests(unittest.TestCase):
    def setUp(self):
        self.m=dict(image_id='sha256:'+'a'*64,image_reference='dsig-rec-candidate:test',
                    git_commit='b'*40,environment='REC',production_authorized=False)
        self.obj=dict(Id=self.m['image_id'],Config=dict(Labels={'org.opencontainers.image.revision':'b'*40}))
    def test_nominal(self):
        invoke=Mock(return_value=json.dumps([self.obj]).encode())
        r=review(self.m,invoke=invoke)
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['operational_permit'])
        self.assertEqual(invoke.call_count,3)
        self.assertTrue(all(c.args[0][1:3]==['image','inspect'] for c in invoke.call_args_list))
    def test_tag_moved(self):
        other=dict(self.obj,Id='sha256:'+'c'*64)
        invoke=Mock(side_effect=[json.dumps([self.obj]).encode(),json.dumps([self.obj]).encode(),json.dumps([other]).encode()])
        self.assertEqual(review(self.m,invoke=invoke)['status'],'BLOCKED')
    def test_prod_rejected(self):
        self.m['environment']='PROD'
        invoke=Mock()
        self.assertEqual(review(self.m,invoke=invoke)['status'],'BLOCKED')
        invoke.assert_not_called()
