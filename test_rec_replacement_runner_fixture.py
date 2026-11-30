import unittest
import subprocess
from unittest.mock import Mock
from rec_transaction_journal import digest
from rec_replacement_runner_fixture import COMMAND,exercise

class ReplacementRunnerTests(unittest.TestCase):
    def setUp(self):
        self.p=dict(status='PASS',scope='rec_replacement_plan_only',operational_permit=False,
                    production_authorized=False,activation_executed=False,preserve_volume=True,
                    command_plan=list(COMMAND),command_plan_sha256=digest(list(COMMAND)))
    def test_exact_command_once(self):
        f=Mock()
        r=exercise(self.p,fixture_executor=f)
        self.assertEqual(r['status'],'PASS')
        f.assert_called_once_with(list(COMMAND))
        self.assertFalse(r['activation_executed'])
    def test_other_service_rejected(self):
        self.p['command_plan'][-1]='app'
        self.p['command_plan_sha256']=digest(self.p['command_plan'])
        f=Mock()
        self.assertEqual(exercise(self.p,fixture_executor=f)['status'],'BLOCKED')
        f.assert_not_called()
    def test_timeout_not_retried(self):
        f=Mock(side_effect=subprocess.TimeoutExpired(COMMAND,30))
        r=exercise(self.p,fixture_executor=f)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertTrue(r['manual_review_required'])
        f.assert_called_once()
