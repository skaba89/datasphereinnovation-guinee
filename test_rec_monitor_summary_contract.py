import unittest
from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS
from rec_monitor_readiness_summary import summarize

class StrictSummaryTests(unittest.TestCase):
    def report(self):
        return dict(scope='dynamic_rec_monitor',status='PASS',checks=dict.fromkeys(TOP,True),runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS)
    def test_valid(self):
        self.assertEqual(summarize(self.report())['status'],'PASS')
    def test_authorization_in_report_rejected(self):
        r=self.report()
        r['production_authorized']=True
        self.assertEqual(summarize(r)['status'],'FAIL')
    def test_deferred_requires_reason(self):
        r=self.report()
        r['status']='DEFERRED'
        self.assertEqual(summarize(r)['status'],'FAIL')
        r['reason']='deployment_lock_busy'
        self.assertEqual(summarize(r)['status'],'DEFERRED')
