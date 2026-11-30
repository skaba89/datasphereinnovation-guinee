import unittest
from unittest.mock import patch
from rec_operational_journal_contract import prepare,propose
from rec_config_transition_review import review

class ConfigTransitionTests(unittest.TestCase):
    def setUp(self):
        r=prepare(transaction_id='a'*32,source='b'*40,target='c'*40,rehearsal_head='d'*64,evidence_sha256='e'*64)
        for state in ('AUTHORIZED','ACTIVATING'):
            r=propose(r,expected_head=r['head'],state=state,evidence_sha256='f'*64)
        self.r=r
    def check(self,changed=False,stale=False):
        a={'services':{'dsig':{'image':'a','volume':'data'}}}
        b={'services':{'dsig':{'image':'b','volume':'other' if changed else 'data'}}}
        with patch('rec_config_transition_review.manifest_config',side_effect=[a,b]):
            r=review(self.r,dict(release_id='b'*40,image_id='a'),b'{}',
                dict(release_id='c'*40,image_id='b'),b'{ }',b'[]' if stale else b'{}',expected_head=self.r['head'])
        self.assertFalse(r['operational_permit'])
        return r
    def test_nominal(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_changed_volume(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
    def test_stale_config(self):
        self.assertEqual(self.check(stale=True)['status'],'BLOCKED')
