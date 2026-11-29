import unittest
from unittest.mock import patch,MagicMock
from rec_recovery_runtime_position import review

class RecoveryIdentityTests(unittest.TestCase):
    def test_other_project_rejected(self):
        with patch('rec_recovery_runtime_position.exclusive_lock'), patch('rec_recovery_runtime_position.Registry'), patch('rec_recovery_runtime_position.Journal'), patch('rec_recovery_runtime_position.validate',return_value='VERIFYING'), patch('rec_recovery_runtime_position.inspect',return_value={'Config':{'Labels':{'com.docker.compose.project':'other'}}}):
            result=review(registry='r',lock='l',journal='j',invoke=MagicMock())
        self.assertEqual(result['status'],'BLOCKED')
        self.assertNotIn('runtime_position',result)
        self.assertFalse(result['automatic_resume'])
