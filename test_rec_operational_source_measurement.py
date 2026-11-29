import unittest
from unittest.mock import Mock,patch
from rec_operational_source_measurement import collect
from rec_dynamic_alert_policy import RUNTIME

class SourceMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.r=dict(transaction_id='a'*32,source='b'*40,target='c'*40,head='d'*64)
        self.journal=Mock()
        self.journal.read.return_value=self.r
        self.registry=Mock()
        self.registry.active.return_value=(dict(active_release=self.r['source']),b'pointer')
        self.registry.release.return_value=(dict(release_id=self.r['source']),b'config')
    def run_measurement(self,*,changed=False,failed=False):
        before=('1'*64,'2026-01-01T00:00:00Z')
        after=('2'*64,before[1]) if changed else before
        with patch('rec_operational_source_measurement.validate',return_value='AUTHORIZED'),patch('rec_operational_source_measurement.generation',side_effect=[before,after]),patch('rec_operational_source_measurement.capture',return_value=dict(source_container_id=before[0],source_started_at=before[1])),patch('rec_operational_source_measurement.preflight',return_value=dict(status='BLOCKED' if failed else 'PASS',checks=dict.fromkeys(RUNTIME,True))):
            r=collect(self.registry,self.journal,expected_head=self.r['head'],canonical_raw=b'config')
        self.assertFalse(r['operational_permit'])
        return r
    def test_nominal(self):
        self.assertEqual(self.run_measurement()['status'],'PASS')
    def test_generation_changed(self):
        self.assertEqual(self.run_measurement(changed=True)['status'],'BLOCKED')
    def test_preflight_rejected(self):
        self.assertEqual(self.run_measurement(failed=True)['status'],'BLOCKED')
