import os
import tempfile
import unittest
from rec_transaction_journal import Journal
from rec_postactivation_evidence_policy import review

class PostactivationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with Journal(self.tmp.name,owner=os.getuid()) as j:
            r=j.prepare('a'*40,'b'*40,'c'*64)
            for state in ('BACKUP_VERIFIED','AUTHORIZED','ACTIVATING','VERIFYING'):
                r=j.advance(r['transaction_id'],r['head'],state,'d'*64)
        self.r=r
        self.image='sha256:'+'e'*64
        self.cid='f'*64
        self.report=dict(transaction_id=r['transaction_id'],journal_head=r['head'],
            release_id=r['target'],image_id=self.image,container_id=self.cid,
            scope='synthetic_postactivation',checks=dict.fromkeys(('health','ready','sqlite_integrity',
            'runtime_configuration','protected_containers','protected_resources','monitor','stable_generation'),True),
            production_authorized=False,activation_executed=False,operational_permit=False)
    def check(self):
        return review(self.r,self.report,expected_head=self.r['head'],
                      expected_image=self.image,expected_container=self.cid)
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
        self.assertFalse(self.check()['live_state_verified'])
    def test_wrong_container(self):
        self.report['container_id']='0'*64
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_failed_health(self):
        self.report['checks']['health']=False
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_integer_not_boolean(self):
        self.report['checks']['ready']=1
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_missing_protected_resources(self):
        del self.report['checks']['protected_resources']
        self.assertEqual(self.check()['status'],'BLOCKED')

    def test_all_required_checks_fail_closed(self):
        for key in self.report['checks']:
            with self.subTest(check=key):
                self.report['checks'][key]=False
                self.assertEqual(self.check()['status'],'BLOCKED')
                self.report['checks'][key]=True

    def test_authorization_flags_never_accepted(self):
        for key in ('production_authorized','activation_executed','operational_permit'):
            with self.subTest(flag=key):
                self.report[key]=True
                self.assertEqual(self.check()['status'],'BLOCKED')
                self.report[key]=False

    def test_transaction_binding(self):
        for key in ('transaction_id','journal_head','release_id','image_id'):
            with self.subTest(field=key):
                old=self.report[key]
                self.report[key]='incorrect'
                self.assertEqual(self.check()['status'],'BLOCKED')
                self.report[key]=old

    def test_live_scope_rejected(self):
        self.report['scope']='live'
        self.assertEqual(self.check()['status'],'BLOCKED')
