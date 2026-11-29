import unittest
from unittest.mock import patch
from rec_operational_journal_contract import prepare,propose
from rec_operational_postactivation import collect
from rec_dynamic_alert_policy import RUNTIME

class TargetObservationTests(unittest.TestCase):
    def setUp(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING','VERIFYING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        self.r=r
        self.manifest=dict(release_id=r['target'],image_id='sha256:'+'1'*64)
    def check(self,*,changed=False,failed=False,head=None):
        generation=('2'*64,'2026-01-01T00:00:00Z')
        other=('3'*64,generation[1]) if changed else generation
        with patch('rec_operational_postactivation.generation',side_effect=[generation,other]),patch('rec_operational_postactivation.preflight',return_value=dict(status='BLOCKED' if failed else 'PASS',checks=dict.fromkeys(RUNTIME,True))):
            r=collect(self.r,self.manifest,b'config',b'config',expected_head=head or self.r['head'])
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['activation_executed'])
        return r
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_changed_generation(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
    def test_preflight_rejected(self):
        self.assertEqual(self.check(failed=True)['status'],'BLOCKED')
    def test_stale_head(self):
        self.assertEqual(self.check(head='0'*64)['status'],'BLOCKED')
