import unittest

from rec_monitor_parity_gate import qualify
from rec_dynamic_alert_policy import TOP,RUNTIME,FLAGS


class MonitorParityGateTests(unittest.TestCase):
    def setUp(self):
        names=['synthetic_'+str(i) for i in range(25)]
        self.baseline=dict(check_ids=names,monitor_sha256='c'*64)
        self.legacy=dict(checks=dict.fromkeys(names,True),monitor_sha256='c'*64,
                         status='PASS',release='a'*40,container_id='b'*64,
                         started_at='synthetic-start',observed_at=1000)
        self.dynamic=dict(release='a'*40,container_id='b'*64,
                          started_at='synthetic-start',observed_at=1001,
                          report=dict(scope='dynamic_rec_monitor',status='PASS',
                                      active_release='a'*40,checks=dict.fromkeys(TOP,True),
                                      runtime_checks=dict.fromkeys(RUNTIME,True),**FLAGS))

    def gate(self):
        result=qualify(self.legacy,self.dynamic,self.baseline,now=1010)
        for key in ('legacy_replacement_authorized','installation_authorized',
                    'live_evidence_authenticated','control_equivalence_proven',*FLAGS):
            self.assertIs(result[key],False)
        return result

    def test_matching_synthetic_reports(self):
        self.assertEqual(self.gate()['status'],'PASS')

    def test_missing_legacy_check(self):
        self.legacy['checks'].pop('synthetic_0')
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_duplicate_baseline(self):
        self.baseline['check_ids'][0]=self.baseline['check_ids'][1]
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_changed_monitor(self):
        self.legacy['monitor_sha256']='d'*64
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_legacy_failure(self):
        self.legacy['checks']['synthetic_0']=False
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_dynamic_failure(self):
        self.dynamic['report']['runtime_checks']['health']=False
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_different_container(self):
        self.dynamic['container_id']='d'*64
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_restart(self):
        self.dynamic['started_at']='another-start'
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_stale(self):
        self.legacy['observed_at']=800
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_future(self):
        self.dynamic['observed_at']=1011
        self.assertEqual(self.gate()['status'],'BLOCKED')

    def test_missing_report(self):
        self.dynamic={}
        self.assertEqual(self.gate()['status'],'BLOCKED')
