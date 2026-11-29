import unittest
from unittest.mock import patch
from rec_observed_postactivation import collect
from rec_dynamic_alert_policy import RUNTIME

class GenerationBindingTests(unittest.TestCase):
    def test_report_binds_start_generation(self):
        image='sha256:'+'a'*64
        item=dict(Id='b'*64,Image=image,State=dict(StartedAt='2026-11-29T12:00:00Z',Status='running',Health={'Status':'healthy'}))
        with patch('rec_observed_postactivation.validate',return_value='VERIFYING'), patch('rec_observed_postactivation.inspect',return_value=item), patch('rec_observed_postactivation.preflight',return_value=dict(status='PASS',checks=dict.fromkeys(RUNTIME,True))):
            r=collect(dict(target='r',transaction_id='t',head='h'),dict(release_id='r',image_id=image),b'',b'')
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(r['started_at'],item['State']['StartedAt'])
        self.assertFalse(r['operational_permit'])
