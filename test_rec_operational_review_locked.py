import unittest
from unittest.mock import Mock,patch
from pathlib import Path
from rec_operational_review_locked import review_locked

class CallerLockedReviewTests(unittest.TestCase):
    def test_stale_head_blocks_before_io(self):
        store,log=Mock(),Mock()
        log.read.return_value={'head':'0'*64}
        with patch('rec_operational_review_locked.validate',return_value='AUTHORIZED'):
            result=review_locked(store=store,log=log,evidence_root=Path('/unused'),
                backup_root=Path('/unused'),canonical_path=Path('/unused'),expected_head='a'*64,
                receipt={},rehearsal_envelope={},rehearsal_public=b'',rehearsal_pin='',
                rehearsal_ledger=Path('/unused'),operational_envelope={},operational_public=b'',
                operational_pin='',qualification_sha256='b'*64,expected_nonce='c'*64)
        self.assertEqual(result['status'],'BLOCKED')
        self.assertFalse(result['operational_permit'])
        self.assertFalse(result['nonce_consumed'])
        store.active.assert_not_called()
