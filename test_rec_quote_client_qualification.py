import os
import unittest
from unittest.mock import patch
from rec_isolated_application_probe import probe


class QuoteClientQualificationTests(unittest.TestCase):
    def test_actual_quote_and_client_workflow(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe(business=True)
        self.assertEqual(result['status'],'PASS')
        for key in ('quote_arithmetic','quote_transmission','quote_acceptance',
                    'quote_version_protection','won_opportunity','client_conversion'):
            self.assertIs(result[key],True)
        self.assertFalse(result['activation_executed'])

    def test_default_contract_unchanged(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe()
        self.assertNotIn('quote_acceptance',result)
        self.assertEqual(result['status'],'PASS')
