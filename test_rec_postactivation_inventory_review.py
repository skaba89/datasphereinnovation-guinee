import os
import tempfile
import unittest
from rec_transaction_journal import Journal,digest
from rec_protected_inventory_journal import FLAGS
from rec_postactivation_inventory_review import review
from rec_protected_docker_resources import REC_VOLUME

class PostInventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old='a'*64
        self.new='b'*64
        with Journal(self.tmp.name,owner=os.getuid()) as j:
            r=j.prepare('a'*40,'b'*40,'c'*64)
            for state in ('BACKUP_VERIFIED','AUTHORIZED'):
                r=j.advance(r['transaction_id'],r['head'],state,'d'*64)
            self.baseline=dict(transaction_id=r['transaction_id'],source=r['source'],target=r['target'],
                authorized_head=r['head'],source_container_id=self.old,
                containers=dict(schema_version=1,rec_id=self.old,protected={'c'*64:{'status':'running'}}),
                resources=dict(schema_version=1,rec_id=self.old,volumes={REC_VOLUME:'d'*64},networks={'e'*64:'f'*64}),**FLAGS)
            self.sha=digest(self.baseline)
            r=j.advance(r['transaction_id'],r['head'],'ACTIVATING',self.sha)
            self.r=j.advance(r['transaction_id'],r['head'],'VERIFYING','d'*64)
        self.a=self.baseline['containers']|{'rec_id':self.new}
        self.b=self.baseline['resources']|{'rec_id':self.new}
    def check(self):
        return review(self.r,self.baseline,self.a,self.b,expected_baseline_sha256=self.sha,new_cid=self.new)
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
        self.assertFalse(self.check()['operational_permit'])
    def test_changed_resources(self):
        self.b['volumes']={REC_VOLUME:'0'*64}
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_changed_baseline(self):
        self.baseline['authorized_head']='0'*64
        self.assertEqual(self.check()['status'],'BLOCKED')
