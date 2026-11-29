import unittest
from unittest.mock import patch,MagicMock
from pathlib import Path
from rec_operational_authorization_review import review

class AuthorizationReviewTests(unittest.TestCase):
    def test_busy_lock_fails_closed(self):
        with patch('rec_operational_authorization_review.exclusive_lock',side_effect=BlockingIOError):
            r=review(registry=Path('/unused'),lock=Path('/unused'),journal=Path('/unused'),
                evidence_root=Path('/unused'),backup_root=Path('/unused'),canonical_path=Path('/unused'),
                expected_head='a'*64,receipt={},rehearsal_envelope={},rehearsal_public=b'',
                rehearsal_pin='',rehearsal_ledger=Path('/unused'),operational_envelope={},
                operational_public=b'',operational_pin='',qualification_sha256='b'*64,expected_nonce='c'*64)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['nonce_consumed'])
    def test_stale_journal_rejected_before_evidence(self):
        with patch('rec_operational_authorization_review.exclusive_lock'),patch('rec_operational_authorization_review.Registry'),patch('rec_operational_authorization_review.Journal') as j,patch('rec_operational_authorization_review.validate',return_value='AUTHORIZED'),patch('rec_operational_authorization_review.evidence') as e:
            j.return_value.__enter__.return_value.read.return_value={'head':'0'*64}
            r=review(registry=Path('/unused'),lock=Path('/unused'),journal=Path('/unused'),
                evidence_root=Path('/unused'),backup_root=Path('/unused'),canonical_path=Path('/unused'),
                expected_head='a'*64,receipt={},rehearsal_envelope={},rehearsal_public=b'',
                rehearsal_pin='',rehearsal_ledger=Path('/unused'),operational_envelope={},
                operational_public=b'',operational_pin='',qualification_sha256='b'*64,expected_nonce='c'*64)
        self.assertEqual(r['status'],'BLOCKED')
        e.assert_not_called()
