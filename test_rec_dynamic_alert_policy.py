import unittest
from rec_dynamic_alert_policy import evaluate, initial, TOP, RUNTIME, FLAGS


class DynamicAlertTests(unittest.TestCase):
    def setUp(self):
        self.report=dict(status='PASS',scope='dynamic_rec_monitor',
                         checks=dict.fromkeys(TOP,True),
                         runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS)
        self.state=initial()

    def run_at(self,now=1000):
        result=evaluate(self.report,self.state,now=now)
        for k in FLAGS:
            self.assertIs(result[k],False)
        return result

    def fail(self,key='health'):
        self.report['status']='FAIL'
        self.report['checks']['runtime']=False
        self.report['runtime_checks'][key]=False

    def commit(self,now=1000):
        result=self.run_at(now)
        self.state=result['next_state']
        return result

    def test_healthy(self):
        self.assertEqual(self.run_at()['action'],'NONE')

    def test_new_incident(self):
        self.fail()
        self.assertEqual(self.run_at()['action'],'INCIDENT')

    def test_deduplicate(self):
        self.fail()
        self.commit()
        self.assertEqual(self.run_at(1001)['action'],'NONE')

    def test_reminder(self):
        self.fail()
        self.commit()
        self.assertEqual(self.run_at(2800)['action'],'REMINDER')

    def test_changed_incident(self):
        self.fail()
        self.commit()
        self.fail('isolation')
        self.assertEqual(self.run_at(1001)['action'],'INCIDENT')

    def test_recovery(self):
        self.fail()
        self.commit()
        self.report['status']='PASS'
        self.report['checks']['runtime']=True
        self.report['runtime_checks']['health']=True
        self.assertEqual(self.commit(1001)['action'],'RECOVERY')
        self.assertEqual(self.run_at(1002)['action'],'NONE')

    def test_delivery_failure_state_not_committed(self):
        self.fail()
        self.assertEqual(self.run_at()['action'],'INCIDENT')
        self.assertEqual(self.run_at(1001)['action'],'INCIDENT')
        self.assertEqual(self.state,initial())

    def test_short_deferral(self):
        self.report.update(status='DEFERRED',reason='deployment_lock_busy')
        self.assertEqual(self.commit()['action'],'NONE')
        self.assertEqual(self.run_at(1299)['action'],'NONE')

    def test_prolonged_deferral(self):
        self.report.update(status='DEFERRED',reason='deployment_lock_busy')
        self.commit()
        self.assertEqual(self.run_at(1300)['action'],'INCIDENT')

    def test_deferral_not_recovery(self):
        self.fail()
        self.commit()
        self.report.update(status='DEFERRED',reason='deployment_lock_busy')
        self.assertEqual(self.run_at(1001)['action'],'NONE')

    def test_invalid_pass(self):
        self.report['runtime_checks']['health']=False
        self.assertEqual(self.run_at()['action'],'INCIDENT')

    def test_unknown_report_fields_not_leaked(self):
        self.fail()
        self.report['reason']='PRIVATE_SECRET'
        self.assertNotIn('PRIVATE_SECRET',self.run_at()['message'])

    def test_unknown_check_rejected(self):
        self.report['checks']['PRIVATE_SECRET']=False
        result=self.run_at()
        self.assertEqual(result['action'],'INCIDENT')
        self.assertNotIn('PRIVATE_SECRET',result['message'])

    def test_clock_regression(self):
        self.fail()
        self.commit()
        with self.assertRaises(ValueError):
            self.run_at(999)
