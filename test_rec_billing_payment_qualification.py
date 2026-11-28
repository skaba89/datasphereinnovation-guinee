import os
import unittest
from unittest.mock import patch
from rec_isolated_application_probe import probe


class BillingPaymentQualificationTests(unittest.TestCase):
    def test_actual_financial_workflow(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe(business=True)
        self.assertEqual(result['status'],'PASS')
        for key in ('invoice_limit','schedule_reconciliation','payment_protection',
                    'receivables_aging','manual_reminder','financial_totals'):
            self.assertIs(result[key],True)
        self.assertFalse(result['activation_executed'])

    def test_default_report_preserved(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe()
        self.assertEqual(result['status'],'PASS')
        self.assertNotIn('invoice_limit',result)
