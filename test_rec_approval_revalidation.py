import unittest
import sqlite3
from contextlib import closing
from datetime import datetime,timedelta,timezone
import test_rec_rehearsal_orchestrator as fixtures
from rec_approval_revalidation import review,review_historical


class ApprovalRevalidationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.RehearsalTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        record=self.f.backup(self.f.prepare())
        self.envelope=self.f.envelope(record)
        self.record=self.f.approve(self.envelope)
        self.now=datetime.now(timezone.utc)

    def run_review(self,reviewer=review,**overrides):
        args=dict(approved_pin=self.f.pin,ledger=self.f.orch.ledger,
                  target_manifest=self.f.f.candidate,source_manifest=self.f.f.active,
                  expected_head=self.record['head'],now=self.now)
        args.update(overrides)
        result=reviewer(self.record,self.f.receipt,self.envelope,self.f.public,**args)
        self.assertFalse(result['activation_authorized'])
        self.assertFalse(result['nonce_consumed_again'])
        self.assertFalse(result['archive_bytes_verified'])
        return result

    def test_nominal(self):
        self.assertEqual(self.run_review()['status'],'PASS')
        self.assertEqual(self.run_review()['status'],'PASS')

    def test_expired(self):
        self.assertEqual(self.run_review(now=self.now+timedelta(minutes=11))['status'],'BLOCKED')

    def test_wrong_pin(self):
        self.assertEqual(self.run_review(approved_pin='0'*64)['status'],'BLOCKED')

    def test_wrong_head(self):
        self.assertEqual(self.run_review(expected_head='0'*64)['status'],'BLOCKED')

    def test_changed_receipt(self):
        self.f.receipt['archive_sha256']='0'*64
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_changed_envelope(self):
        self.envelope['signature']='invalid'
        self.assertEqual(self.run_review()['status'],'BLOCKED')

    def test_missing_ledger(self):
        self.assertEqual(self.run_review(ledger=self.f.orch.ledger.parent/'missing' / self.f.orch.ledger.name)['status'],'BLOCKED')

    def test_changed_target_image(self):
        target=dict(self.f.f.candidate,image_id='sha256:'+'0'*64)
        self.assertEqual(self.run_review(target_manifest=target)['status'],'BLOCKED')

    def test_historical_expired_is_audit_only(self):
        result=self.run_review(reviewer=review_historical,now=self.now+timedelta(minutes=11))
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['scope'],'historical_rehearsal_approval_review')
        self.assertFalse(result['operational_permit'])
        self.assertFalse(result['production_authorized'])
        self.assertEqual(self.run_review(now=self.now+timedelta(minutes=11))['status'],'BLOCKED')

    def test_historical_invalid_consumption_time(self):
        for value in ('invalid','2000-01-01T00:00:00Z','2099-01-01T00:00:00Z',
                      self.envelope['payload']['expires_at']):
            with self.subTest(value=value):
                with closing(sqlite3.connect(self.f.orch.ledger)) as db:
                    with db:
                        db.execute('UPDATE rec_rehearsal_consumed SET consumed_at=?',(value,))
                self.assertEqual(self.run_review(reviewer=review_historical)['status'],'BLOCKED')

    def test_historical_wrong_pin(self):
        self.assertEqual(self.run_review(reviewer=review_historical,approved_pin='0'*64)['status'],'BLOCKED')

    def test_historical_wrong_head(self):
        self.assertEqual(self.run_review(reviewer=review_historical,expected_head='0'*64)['status'],'BLOCKED')
