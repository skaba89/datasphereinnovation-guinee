import os
import unittest
from unittest.mock import patch
from rec_isolated_application_probe import probe


class CommercialConversionProbeTests(unittest.TestCase):
    def test_real_http_conversion(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe(business=True)
        self.assertEqual(result['status'],'PASS')
        for key in ('request_conversion','conversion_idempotent','organization_link',
                    'organization_deduplication','premature_client_conversion_refused'):
            self.assertIs(result[key],True)
        self.assertFalse(result['activation_executed'])

    def test_default_report_preserved(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe()
        self.assertNotIn('request_conversion',result)
        self.assertEqual(result['status'],'PASS')
