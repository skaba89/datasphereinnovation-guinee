import unittest
from unittest.mock import patch
from rec_rollback_command_plan import review
from rec_replacement_runner_fixture import COMMAND
from rec_transaction_journal import digest

class RollbackCommandInvariantTests(unittest.TestCase):
    def test_guard_and_command_digest(self):
        source={'image_id':'sha256:'+'1'*64}
        args=({},source,b'a',{},b'b',b'b')
        proof=dict(status='PASS',preserve_volume=True,restore_database=False,proposed_sha256='a'*64)
        with patch('rec_rollback_command_plan.config_review',return_value=proof):
            r=review(*args,expected_head='b'*64)
            self.assertEqual(r['command_plan_sha256'],digest(list(COMMAND)))
            self.assertFalse(r['rollback_executed'])
            proof['preserve_volume']=False
            self.assertEqual(review(*args,expected_head='b'*64)['status'],'BLOCKED')
