import unittest
from unittest.mock import patch
from rec_transaction_journal import digest
from rec_rollback_volume_review import review

class RollbackVolumeTests(unittest.TestCase):
    def check(self,changed=False):
        g=('1'*64,'time')
        v=dict(Name='dsig-rec_dsig-data',Driver='local')
        with patch('rec_rollback_volume_review.generation',return_value=g),patch('rec_rollback_volume_review.inspect_resource',side_effect=[v,dict(v,Driver='other') if changed else v]):
            r=review({},expected_generation_sha256=digest(list(g)),expected_volume_sha256=digest(v))
        self.assertFalse(r['volume_data_integrity_verified'])
        self.assertFalse(r['rollback_executed'])
        return r
    def test_stable(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_changed_volume(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
