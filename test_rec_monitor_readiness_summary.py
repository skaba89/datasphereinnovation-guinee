import unittest
from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS
from rec_monitor_readiness_summary import summarize

class ReadinessSummaryTests(unittest.TestCase):
    def test_valid_summary(self):
        r=dict(scope='dynamic_rec_monitor',status='PASS',checks=dict.fromkeys(TOP,True),runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS)
        self.assertEqual(summarize(r)['status'],'PASS')
        r['runtime_checks']['health']=False
        self.assertEqual(summarize(r)['status'],'FAIL')
        self.assertIn('runtime.health',summarize(r)['failed_checks'])
    def test_no_secret_output(self):
        self.assertNotIn('secret-value',str(summarize({'scope':'dynamic_rec_monitor','token':'secret-value'})))
