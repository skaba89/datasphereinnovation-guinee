import unittest
from unittest.mock import patch
from rec_operational_journal_contract import prepare,propose
from rec_registry_reader import sha
from rec_operational_replacement_plan import review

class ReplacementPlanTests(unittest.TestCase):
    def setUp(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        self.r=r
    def check(self,changed=False):
        a={'services':{'dsig':{'image':'old','volumes':['data']}}}
        b={'services':{'dsig':{'image':'new','volumes':['other' if changed else 'data']}}}
        with patch('rec_operational_replacement_plan.manifest_config',side_effect=[a,b]):
            r=review(self.r,dict(release_id='b'*40,image_id='old'),b'a',
                dict(release_id='c'*40,image_id='new'),b'b',expected_head=self.r['head'],expected_config_sha256=sha(b'b'))
        self.assertFalse(r['operational_permit'])
        return r
    def test_service_only(self):
        r=self.check()
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(r['command_plan'][-1],'dsig')
        self.assertIn('--no-deps',r['command_plan'])
        self.assertIn('--no-build',r['command_plan'])
        self.assertNotIn('--volumes',r['command_plan'])
    def test_volume_change(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
