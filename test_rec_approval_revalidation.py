import unittest
from datetime import datetime,timedelta,timezone
import test_rec_rehearsal_orchestrator as fixtures
from rec_approval_revalidation import review


class ApprovalRevalidationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.RehearsalTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        record=self.f.backup(self.f.prepare())
        self.envelope=self.f.envelope(record)
        self.record=self.f.approve(self.envelope)
        self.now=datetime.now(timezone.utc)

    def run_review(self,**overrides):
        args=dict(approved_pin=self.f.pin,ledger=self.f.orch.ledger,
                  target_manifest=self.f.f.candidate,source_manifest=self.f.f.active,
                  expected_head=self.record['head'],now=self.now)
        args.update(overrides)
        result=review(self.record,self.f.receipt,self.envelope,self.f.public,**args)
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
