import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS
from rec_dynamic_alert_delivery import initialize,deliver,NAME,LOCK
from rec_registry_cli import exclusive_lock


class AlertDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory=Path(temp.name)
        initialize(self.directory,owner=os.getuid())
        self.report=dict(status='FAIL',scope='dynamic_rec_monitor',
                         checks=dict.fromkeys(TOP,True),
                         runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS)
        self.report['checks']['runtime']=False
        self.report['runtime_checks']['health']=False
        self.messages=[]

    def send(self,message):
        self.messages.append(message)
        return True

    def run_delivery(self,now=1000,send=None):
        result=deliver(self.directory,self.report,now=now,send=send or self.send,owner=os.getuid())
        for flag in FLAGS:
            self.assertIs(result[flag],False)
        return result

    def test_delivery_and_persistent_dedup(self):
        self.assertTrue(self.run_delivery()['delivery_confirmed'])
        self.assertEqual(self.run_delivery(1001)['action'],'NONE')
        self.assertEqual(len(self.messages),1)

    def test_rejected_transport_keeps_state(self):
        before=(self.directory/NAME).read_bytes()
        self.assertEqual(self.run_delivery(send=lambda _:False)['status'],'FAIL')
        self.assertEqual((self.directory/NAME).read_bytes(),before)
        self.assertTrue(self.run_delivery(1001)['delivery_confirmed'])

    def test_transport_exception_keeps_state(self):
        def broken(_):
            raise RuntimeError('secret')
        result=self.run_delivery(send=broken)
        self.assertEqual(result['status'],'FAIL')
        self.assertNotIn('secret',str(result))
        self.assertTrue(self.run_delivery(1001)['delivery_confirmed'])

    def test_non_boolean_receipt(self):
        self.assertFalse(self.run_delivery(send=lambda _:1)['delivery_confirmed'])

    def test_lock_contention(self):
        with exclusive_lock(self.directory/LOCK,os.getuid()):
            self.assertEqual(self.run_delivery()['status'],'DEFERRED')
        self.assertEqual(self.messages,[])

    def test_missing_state_no_reinitialize(self):
        (self.directory/NAME).unlink()
        self.assertEqual(self.run_delivery()['status'],'FAIL')
        self.assertFalse((self.directory/NAME).exists())

    def test_corrupt_state(self):
        (self.directory/NAME).write_text('{}')
        self.assertEqual(self.run_delivery()['status'],'FAIL')
        self.assertEqual(self.messages,[])

    def test_symlink_refused(self):
        state=self.directory/NAME
        other=self.directory/'other'
        state.rename(other)
        state.symlink_to(other)
        self.assertEqual(self.run_delivery()['status'],'FAIL')

    def test_permissions_refused(self):
        (self.directory/NAME).chmod(0o644)
        self.assertEqual(self.run_delivery()['status'],'FAIL')

    def test_no_reset(self):
        with self.assertRaises(FileExistsError):
            initialize(self.directory,owner=os.getuid())

    def test_commit_failure_after_delivery(self):
        with patch('rec_dynamic_alert_delivery.write_state',side_effect=OSError('synthetic failure')):
            result=self.run_delivery()
        self.assertTrue(result['delivery_confirmed'])
        self.assertFalse(result['state_committed'])
        self.assertTrue(self.run_delivery(1001)['delivery_confirmed'])

    def test_recovery_confirmed(self):
        self.run_delivery()
        self.report['status']='PASS'
        self.report['checks']['runtime']=True
        self.report['runtime_checks']['health']=True
        self.assertEqual(self.run_delivery(1001)['action'],'RECOVERY')
        self.assertEqual(self.run_delivery(1002)['action'],'NONE')

    def test_deferral_persisted_without_delivery(self):
        self.report.update(status='DEFERRED',reason='deployment_lock_busy')
        self.assertEqual(self.run_delivery()['action'],'NONE')
        self.assertEqual(self.run_delivery(1300)['action'],'INCIDENT')
