import unittest
from unittest.mock import Mock
from prod_backup_slot_remote import verify_remote

class RemoteCreateSelectorTests(unittest.TestCase):
    def test_invalid_selector_no_remote_access(self):
        remote=Mock()
        for invalid in (1,0,None,'true',[]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                verify_remote(root='unused',now=None,public=None,pin=None,key=None,run_id='a'*32,bucket_id='bucket123',remote=remote,allow_create=invalid)
        self.assertEqual(remote.mock_calls,[])
