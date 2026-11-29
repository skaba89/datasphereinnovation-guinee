import unittest
from rec_operational_rollback_contract import review

class RollbackContractTests(unittest.TestCase):
    def setUp(self):
        self.e=dict(environment='REC',source='a'*40,target='b'*40,source_image='sha256:'+'c'*64,
                    target_image='sha256:'+'d'*64,current_image='sha256:'+'d'*64,
                    volume_name='dsig-rec_dsig-data',volume_identity_sha256='e'*64,snapshot_sha256='f'*64,
                    generation_sha256='1'*64,journal_head='2'*64,prod_locked=True,writes_quiesced=True,
                    compatibility_verified=True,volume_preserved=True)
    def test_nominal_contract_only(self):
        r=review(self.e,expected=self.e.copy())
        self.assertEqual(r['status'],'PASS')
        self.assertTrue(r['preserve_volume'])
        for k in ('restore_database','rollback_executed','operational_permit','production_authorized','live_state_verified'):
            self.assertFalse(r[k])
    def test_block_unsafe(self):
        for k,v in dict(prod_locked=False,writes_quiesced=False,compatibility_verified=False,volume_preserved=False,
                        environment='PROD',volume_name='wrong',current_image='sha256:'+'c'*64).items():
            e=dict(self.e,**{k:v})
            self.assertEqual(review(e,expected=e.copy())['status'],'BLOCKED')
    def test_changed_binding(self):
        self.assertEqual(review(dict(self.e,snapshot_sha256='0'*64),expected=self.e)['status'],'BLOCKED')
