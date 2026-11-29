import unittest
from unittest.mock import patch
from rec_dynamic_alert_policy import RUNTIME
from rec_observed_postactivation import collect

class BoundObservationTests(unittest.TestCase):
    def observe(self, checks, health='healthy'):
        image='sha256:'+'a'*64
        item=dict(Id='b'*64,Image=image,State=dict(StartedAt='2026-11-29T12:00:00Z',Status='running',Health={'Status':health}))
        record=dict(target='r',transaction_id='t',head='h')
        with patch('rec_observed_postactivation.validate',return_value='VERIFYING'), patch('rec_observed_postactivation.inspect',return_value=item), patch('rec_observed_postactivation.preflight',return_value=dict(status='PASS',checks=checks)):
            return collect(record,dict(release_id='r',image_id=image),b'',b'')
    def test_complete(self):
        r=self.observe(dict.fromkeys(RUNTIME,True))
        self.assertEqual(r['status'],'PASS')
        self.assertFalse(r['operational_permit'])
    def test_incomplete(self):
        self.assertEqual(self.observe({})['status'],'BLOCKED')
    def test_unhealthy_after_probe(self):
        self.assertEqual(self.observe(dict.fromkeys(RUNTIME,True),'unhealthy')['status'],'BLOCKED')
