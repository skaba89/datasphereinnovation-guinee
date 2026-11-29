import unittest
from unittest.mock import patch
from rec_observed_postactivation import collect

class ObservedPostactivationTests(unittest.TestCase):
    def test_invalid_journal_blocks(self):
        with patch('rec_observed_postactivation.validate',return_value='AUTHORIZED'), patch('rec_observed_postactivation.inspect') as probe:
            result=collect({}, {}, b'', b'')
            self.assertEqual(result['status'],'BLOCKED')
            probe.assert_not_called()
    def test_unstable_container_blocks(self):
        a=dict(Id='a',Image='i',State={'StartedAt':'t'})
        b=dict(a,Id='b')
        with patch('rec_observed_postactivation.validate',return_value='VERIFYING'), patch('rec_observed_postactivation.inspect',side_effect=[a,b]), patch('rec_observed_postactivation.preflight',return_value={'status':'PASS','checks':{'identity':True}}):
            result=collect({'target':'r'}, {'release_id':'r','image_id':'i'},b'',b'')
            self.assertEqual(result['status'],'BLOCKED')
