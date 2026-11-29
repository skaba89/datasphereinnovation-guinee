import os
import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import Mock

from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS
from rec_dynamic_alert_delivery import initialize,NAME
from rec_monitor_cycle import cycle


class MonitorCycleTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.state=self.root/'state'
        self.state.mkdir(mode=0o700)
        initialize(self.state,owner=os.getuid())
        self.secret=self.root/'credentials.json'
        self.secret.write_text(json.dumps(dict(token='synthetic-token',chat_id='123')))
        self.secret.chmod(0o600)
        self.report=dict(status='PASS',scope='dynamic_rec_monitor',
            checks=dict.fromkeys(TOP,True),runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS)
        self.observe=Mock(return_value=self.report)
        self.transport=Mock(return_value=True)

    def run_cycle(self,notify=False):
        result=cycle(notify=notify,state=self.state,credential_path=self.secret,
                     owner=os.getuid(),observe=self.observe,transport=self.transport)
        for k in FLAGS:
            self.assertIs(result[k],False)
        return result

    def fail(self):
        self.report['status']='FAIL'
        self.report['checks']['runtime']=False
        self.report['runtime_checks']['health']=False

    def test_dry_run_no_state_or_network(self):
        self.fail()
        before=(self.state/NAME).read_bytes()
        self.secret.unlink()
        self.assertEqual(self.run_cycle()['notification_status'],'DRY_RUN')
        self.assertEqual((self.state/NAME).read_bytes(),before)
        self.transport.assert_not_called()

    def test_healthy(self):
        self.assertEqual(self.run_cycle(True)['status'],'PASS')
        self.transport.assert_not_called()

    def test_incident_and_dedup(self):
        self.fail()
        result=self.run_cycle(True)
        self.assertEqual(result['status'],'FAIL')
        self.assertTrue(result['delivery_confirmed'])
        self.assertEqual(self.run_cycle(True)['action'],'NONE')
        self.transport.assert_called_once()

    def test_transport_failure(self):
        self.fail()
        self.transport.return_value=False
        self.assertFalse(self.run_cycle(True)['state_committed'])
        self.transport.return_value=True
        self.assertTrue(self.run_cycle(True)['delivery_confirmed'])

    def test_recovery(self):
        self.fail()
        self.run_cycle(True)
        self.report['status']='PASS'
        self.report['checks']['runtime']=True
        self.report['runtime_checks']['health']=True
        self.assertEqual(self.run_cycle(True)['action'],'RECOVERY')
        self.assertEqual(self.transport.call_count,2)

    def test_bad_permissions(self):
        self.secret.chmod(0o644)
        self.fail()
        self.assertEqual(self.run_cycle(True)['status'],'FAIL')
        self.transport.assert_not_called()

    def test_symlink_credentials(self):
        other=self.root/'other'
        self.secret.rename(other)
        self.secret.symlink_to(other)
        self.assertEqual(self.run_cycle(True)['status'],'FAIL')
        self.transport.assert_not_called()

    def test_observation_exception_redacted(self):
        self.observe.side_effect=RuntimeError('synthetic-secret')
        result=self.run_cycle(True)
        self.assertEqual(result['status'],'FAIL')
        self.assertNotIn('synthetic-secret',str(result))
        self.transport.assert_not_called()

    def test_lock_deferral(self):
        self.report.update(status='DEFERRED',reason='deployment_lock_busy')
        self.assertEqual(self.run_cycle(True)['status'],'DEFERRED')
        self.transport.assert_not_called()

    def test_transport_exception_preserves_ledger(self):
        self.fail()
        before=(self.state/NAME).read_bytes()
        self.transport.side_effect=RuntimeError('synthetic-secret')
        result=self.run_cycle(True)
        self.assertEqual(result['status'],'FAIL')
        self.assertFalse(result['state_committed'])
        self.assertNotIn('synthetic-secret',str(result))
        self.assertEqual((self.state/NAME).read_bytes(),before)
        self.transport.side_effect=None
        self.assertTrue(self.run_cycle(True)['delivery_confirmed'])

    def test_transport_truthy_non_boolean_not_accepted(self):
        self.fail()
        before=(self.state/NAME).read_bytes()
        self.transport.return_value=1
        result=self.run_cycle(True)
        self.assertFalse(result['delivery_confirmed'])
        self.assertFalse(result['state_committed'])
        self.assertEqual((self.state/NAME).read_bytes(),before)

    def test_missing_credentials_fail_closed(self):
        self.fail()
        self.secret.unlink()
        before=(self.state/NAME).read_bytes()
        self.assertEqual(self.run_cycle(True)['status'],'FAIL')
        self.transport.assert_not_called()
        self.assertEqual((self.state/NAME).read_bytes(),before)
