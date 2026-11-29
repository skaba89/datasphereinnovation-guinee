import unittest
from unittest.mock import MagicMock, patch
from rec_recovery_readonly_review import review

class RegistryRecoveryConsistencyTests(unittest.TestCase):
    def scenario(self, revision, changed=False):
        record=dict(source='a',target='b',head='h',transaction_id='t')
        store=MagicMock()
        store.active.side_effect=[({'active_release':revision},b'x'),({'active_release':revision},b'y' if changed else b'x')]
        store.release.side_effect=lambda r: ({'release_id':r},b'config')
        log=MagicMock()
        log.read.return_value=record
        with patch('rec_recovery_readonly_review.exclusive_lock'), patch('rec_recovery_readonly_review.Registry') as reg, patch('rec_recovery_readonly_review.Journal') as journal, patch('rec_recovery_readonly_review.validate',return_value='VERIFYING'):
            reg.return_value.__enter__.return_value=store
            journal.return_value.__enter__.return_value=log
            return review(registry='r',lock='l',journal='j')
    def test_target_pointer_requires_runtime_measurement(self):
        r=self.scenario('b')
        self.assertEqual(r['pointer_position'],'TARGET')
        self.assertTrue(r['recovery_requires_runtime_measurement'])
        self.assertEqual(r['status'],'BLOCKED')
        self.assertFalse(r['automatic_resume'])
    def test_changed_pointer_rejected(self):
        self.assertNotIn('registry_stable',self.scenario('a',True))
