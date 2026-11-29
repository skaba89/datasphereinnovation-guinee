import unittest
from unittest.mock import patch,MagicMock
from rec_locked_postactivation_review import collect

class LockedGenerationTests(unittest.TestCase):
    def test_restarted_container_blocks(self):
        record={'head':'h','source':'a','target':'b'}
        first={'Id':'c','Image':'i','State':{'StartedAt':'before'}}
        last=dict(first,State={'StartedAt':'after'})
        with patch('rec_locked_postactivation_review.exclusive_lock'), patch('rec_locked_postactivation_review.Registry') as reg, patch('rec_locked_postactivation_review.Journal') as journal, patch('rec_locked_postactivation_review.validate',return_value='VERIFYING'), patch('rec_locked_postactivation_review.read_private',return_value=b'{}'), patch('rec_locked_postactivation_review.digest',return_value='d'), patch('rec_locked_postactivation_review.os.open',return_value=1), patch('rec_locked_postactivation_review.os.close'), patch('rec_locked_postactivation_review.checked_dir'), patch('rec_locked_postactivation_review.inspect',side_effect=[first,last]), patch('rec_locked_postactivation_review.containers',return_value={'status':'PASS','snapshot':{}}), patch('rec_locked_postactivation_review.resources',return_value={'status':'PASS','snapshot':{}}), patch('rec_locked_postactivation_review.review',return_value={'status':'PASS'}):
            store=reg.return_value.__enter__.return_value
            store.active.return_value=({'active_release':'a'},b'pointer')
            store.release.return_value=({},b'config')
            journal.return_value.__enter__.return_value.read.return_value=record
            result=collect(registry='r',lock='l',journal='j',expected_head='h',expected_baseline_sha256='d')
        self.assertEqual(result['status'],'BLOCKED')
        self.assertFalse(result['operational_permit'])
