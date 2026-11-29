import unittest
from unittest.mock import patch
from rec_operational_journal_contract import prepare,propose
from rec_transaction_journal import digest
from rec_protected_inventory_journal import FLAGS
from rec_operational_protected_postcheck import review

class ProtectedPostcheckTests(unittest.TestCase):
    def setUp(self):
        self.baseline=dict(source='b'*40,target='c'*40,transaction_id='a'*32,authorized_head='d'*64,
                           source_container_id='1'*64,containers={},resources={},**FLAGS)
        self.h=digest(self.baseline)
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256=self.h if state=='ACTIVATING' else 'f'*64)
        self.r=r
    def check(self,*,changed=False,resource_fail=False,head=None):
        before=('2'*64,'2026-01-01T00:00:00Z')
        after=('3'*64,before[1]) if changed else before
        with patch('rec_operational_protected_postcheck.generation',side_effect=[before,after]),patch('rec_operational_protected_postcheck.containers',return_value=dict(status='PASS',snapshot={})),patch('rec_operational_protected_postcheck.resources',return_value=dict(status='PASS',snapshot={})),patch('rec_operational_protected_postcheck.compare_containers',return_value=dict(status='PASS')),patch('rec_operational_protected_postcheck.compare_resources',return_value=dict(status='BLOCKED' if resource_fail else 'PASS')):
            r=review(self.r,self.baseline,dict(release_id='c'*40),expected_baseline_sha256=self.h,expected_head=head or self.r['head'])
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['volume_data_integrity_verified'])
        return r
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_resource_changed(self):
        self.assertEqual(self.check(resource_fail=True)['status'],'BLOCKED')
    def test_generation_changed(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
    def test_stale_head(self):
        self.assertEqual(self.check(head='0'*64)['status'],'BLOCKED')
