import unittest
from contextlib import nullcontext
from unittest.mock import Mock,patch
from prod_backup_slot_anchored_execution import run

class BackupReservationContractTests(unittest.TestCase):
    def test_truthy_non_boolean_reservation_refused(self):
        for pending,verified in ((1,True),(True,1),(True,'yes')):
            with self.subTest(pending=pending,verified=verified):
                signer=Mock()
                with patch('prod_backup_slot_anchored_execution.guard.private_dir'), patch('prod_backup_slot_anchored_execution.guard.locked',return_value=nullcontext()), patch('prod_backup_slot_anchored_execution.retry.utc',return_value=None), patch('prod_backup_slot_anchored_execution.journal.read',return_value={'status':'COMPLETE','cycle':'fixture','head':'h'}), patch('prod_backup_slot_anchored_execution.mirror.verify',return_value={'status':'DUE'}), patch('prod_backup_slot_anchored_execution.mirror.transition',return_value={'pending':pending,'retry_external_anchor_verified':verified}), patch('prod_backup_slot_anchored_execution.anchor.publish') as publish:
                    with self.assertRaisesRegex(ValueError,'reservation not anchored'):
                        run(root='/fixture-root',retry_state='/fixture-retry',execution_lock='/fixture-lock',clock=lambda:None,signer=signer,pin=None,key=None,run_id='fixture',bucket_id='fixture',remote=Mock())
                    publish.assert_not_called()
