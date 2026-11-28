import os
import unittest
from unittest.mock import patch,Mock
import rec_consolidated_qualification as q


class ConsolidatedQualificationTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{'DSIG_ENV':'REC'})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.business=dict.fromkeys(q.BUSINESS_KEYS,True)
        self.business.update(status='PASS',production_authorized=False,activation_executed=False)
        self.security=dict(tests=25,success=True,skipped=0,expected_failures=0)

    def run_check(self):
        return q.qualify(business_probe=lambda **kwargs:self.business,security_probe=lambda:self.security)

    def test_exact_report(self):
        report=self.run_check()
        self.assertEqual(report['status'],'PASS')
        self.assertFalse(report['operational_permit'])

    def test_business_missing_or_nonboolean(self):
        self.business.pop('client_conversion')
        self.assertEqual(self.run_check()['status'],'BLOCKED')
        self.business['client_conversion']=1
        self.assertEqual(self.run_check()['status'],'BLOCKED')

    def test_security_incomplete_or_skipped(self):
        for update in ({'tests':24},{'skipped':1},{'expected_failures':1},{'success':False},{'success':1}):
            with self.subTest(update=update):
                original=self.security.copy()
                self.security.update(update)
                self.assertEqual(self.run_check()['status'],'BLOCKED')
                self.security=original

    def test_prod_refused_without_execution(self):
        probe=Mock()
        with patch.dict(os.environ,{'DSIG_ENV':'PROD'}):
            report=q.qualify(business_probe=probe,security_probe=probe)
        probe.assert_not_called()
        self.assertEqual(report['status'],'BLOCKED')

    def test_actual_consolidated_qualification(self):
        self.assertEqual(q.qualify()['status'],'PASS')
