import unittest
from rec_operational_journal_contract import prepare,propose
from rec_transaction_journal import digest
from rec_operational_commit_review import review

class CommitReviewTests(unittest.TestCase):
    def setUp(self):
        self.baseline='1'*64
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256=self.baseline if state=='ACTIVATING' else 'f'*64)
        self.r=r
        common=dict(status='PASS',journal_head=r['head'],operational_permit=False,production_authorized=False,activation_executed=False)
        self.runtime=dict(common,scope='operational_target_runtime_observation',transaction_id=r['transaction_id'],target_generation_sha256='2'*64)
        self.protected=dict(common,scope='operational_protected_postcheck',target_generation_sha256='2'*64,baseline_sha256=self.baseline,observations_sha256='3'*64)
        proposed=dict(schema_version=1,environment='REC',active_release=r['target'],previous_release=r['source'],production_authorized=False)
        self.pointer=dict(common,scope='operational_pointer_plan_only',registry_modified=False,post_report_sha256=digest(self.runtime),
                          proposed_pointer=proposed,proposed_pointer_sha256=digest(proposed),expected_pointer_sha256='4'*64)
    def check(self):
        r=review(self.r,self.runtime,self.protected,self.pointer,expected_head=self.r['head'],expected_baseline_sha256=self.baseline)
        self.assertFalse(r['commit_authorized'])
        self.assertFalse(r['operational_permit'])
        return r
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_generation_mismatch(self):
        self.protected['target_generation_sha256']='0'*64
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_wrong_baseline(self):
        self.protected['baseline_sha256']='0'*64
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_pointer_changed(self):
        self.pointer['proposed_pointer']['previous_release']='0'*40
        self.assertEqual(self.check()['status'],'BLOCKED')
    def test_runtime_changed(self):
        self.runtime['transaction_id']='0'*32
        self.assertEqual(self.check()['status'],'BLOCKED')
