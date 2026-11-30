import unittest
from unittest.mock import patch
from rec_rollback_command_plan import review
from rec_replacement_runner_fixture import COMMAND

class ReversePlanTests(unittest.TestCase):
    def test_exact_command_and_blocked_data_restore(self):
        source={'image_id':'sha256:'+'1'*64}
        args=({},source,b'a',{},b'b',b'b')
        proof=dict(status='PASS',preserve_volume=True,restore_database=False,proposed_sha256='a'*64)
        with patch('rec_rollback_command_plan.config_review',return_value=proof):
            r=review(*args,expected_head='b'*64)
            self.assertEqual(r['command_plan'],list(COMMAND))
            self.assertEqual(r['image_id'],source['image_id'])
            self.assertFalse(r['operational_permit'])
            proof['restore_database']=True
            self.assertEqual(review(*args,expected_head='b'*64)['status'],'BLOCKED')
