import os
import tempfile
import unittest
from unittest.mock import Mock
from rec_transaction_journal import Journal
from rec_registry_reader import sha
from rec_active_pointer_transition_plan import review

class PointerPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with Journal(self.tmp.name,owner=os.getuid()) as j:
            r=j.prepare('a'*40,'b'*40,'c'*64)
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING'):
                r=j.advance(r['transaction_id'],r['head'],state,'d'*64)
        self.r=r
        self.registry=Mock()
        self.registry.active.return_value=({'active_release':r['source']},b'pointer')
        self.registry.inventory.return_value=[{'release_id':r[k]} for k in ('source','target')]
        self.registry.release.side_effect=lambda rev:({'image_id':rev},b'config')
        self.post=dict(status='PASS',journal_head=r['head'],operational_permit=False,
                       activation_executed=False,production_authorized=False)
    def check(self,**kw):
        return review(self.registry,self.r,**(dict(expected_head=self.r['head'],
            expected_pointer_sha256=sha(b'pointer'),post_report=self.post)|kw))
    def test_nominal(self):
        result=self.check()
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['proposed_pointer']['active_release'],self.r['target'])
        self.assertFalse(result['registry_modified'])
    def test_stale_pointer(self):
        self.assertEqual(self.check(expected_pointer_sha256='0'*64)['status'],'BLOCKED')
    def test_missing_target(self):
        self.registry.inventory.return_value.pop()
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_failed_post_report(self):
        self.post['status']='BLOCKED'
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_pointer_changed(self):
        self.registry.active.side_effect=[({'active_release':self.r['source']},b'pointer'),({},b'other')]
        self.assertEqual(self.check()['status'],'BLOCKED')
