import unittest
import test_rec_promotion_plan as fixtures
from rec_rollback_policy import plan


class RollbackPolicyTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.PromotionPlanTests()
        self.f.setUp()
        f=self.f
        self.pointer=dict(schema_version=1,environment='REC',production_authorized=False,
                          active_release=f.b,previous_release=f.a)
        self.observation=dict(scope='synthetic_rehearsal',environment='REC',
            release_id=f.b,image_id=f.candidate['image_id'],volume_name='dsig-rec_dsig-data',
            snapshot_sha256='a'*64,generation='b'*64,prod_locked=True,writes_quiesced=True)
        self.compatibility=dict(scope='synthetic_rehearsal',source_image_id=f.candidate['image_id'],
            target_image_id=f.active['image_id'],snapshot_sha256='a'*64,generation='b'*64,
            native_restore_verified=True,integrity_verified=True,foreign_keys_verified=True,
            business_read_write_verified=True,schema_compatible=True,current_snapshot_verified=True)

    def result(self):
        f=self.f
        result=plan(f.candidate,f.after,f.active,f.before,pointer=self.pointer,
                    observation=self.observation,compatibility=self.compatibility)
        for flag in ('rollback_executed','data_restore_authorized','data_restore_executed',
                     'activation_authorized','startup_authorized','production_authorized','live_state_verified'):
            self.assertIs(result[flag],False)
        return result

    def blocked(self):
        result=self.result()
        self.assertEqual(result['status'],'BLOCKED')
        self.assertEqual(result['action'],'MANUAL_REQUIRED')

    def test_image_only(self):
        result=self.result()
        self.assertEqual(result['status'],'PASS')
        self.assertTrue(result['preserve_volume'])
        self.assertFalse(result['restore_database'])

    def test_no_previous(self):
        self.pointer['previous_release']=None
        self.blocked()

    def test_wrong_volume(self):
        self.observation['volume_name']='dsig-prod_prod-data'
        self.blocked()

    def test_writes_not_quiesced(self):
        self.observation['writes_quiesced']=False
        self.blocked()

    def test_prod_unlocked(self):
        self.observation['prod_locked']=False
        self.blocked()

    def test_stale_snapshot(self):
        self.compatibility['snapshot_sha256']='c'*64
        self.blocked()

    def test_stale_generation(self):
        self.compatibility['generation']='c'*64
        self.blocked()

    def test_incompatible_schema(self):
        self.compatibility['schema_compatible']=False
        self.blocked()

    def test_failed_business_write(self):
        self.compatibility['business_read_write_verified']=False
        self.blocked()

    def test_failed_integrity(self):
        self.compatibility['integrity_verified']=False
        self.blocked()

    def test_wrong_target_image(self):
        self.compatibility['target_image_id']=self.f.candidate['image_id']
        self.assertNotEqual(self.compatibility['target_image_id'],self.f.active['image_id'])
        self.blocked()

    def test_real_scope_refused(self):
        self.observation['scope']='live'
        self.blocked()
