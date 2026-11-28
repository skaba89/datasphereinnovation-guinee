import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rec_isolated_application_probe import probe


class SyntheticBusinessProbeTests(unittest.TestCase):
    def test_actual_business_http(self):
        with tempfile.TemporaryDirectory() as directory:
            original=Path(directory)/'untouched.sqlite3'
            original.write_bytes(b'keep')
            with patch.dict(os.environ,{'DSIG_ENV':'REC','DSIG_DB':str(original)}):
                report=probe(business=True)
            self.assertEqual(original.read_bytes(),b'keep')
        self.assertEqual(report['status'],'PASS')
        for key in ('intake','crm_deduplication','status_transition',
                    'authorization_negative','optimistic_conflict'):
            self.assertIs(report[key],True)
        self.assertFalse(report['activation_executed'])

    def test_default_unchanged(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            self.assertNotIn('intake',probe())

    def test_prod_refused(self):
        with patch.dict(os.environ,{'DSIG_ENV':'PROD'}):
            with self.assertRaises(ValueError):
                probe(business=True)

    def test_invalid_selector(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            with self.assertRaises(ValueError):
                probe(business='yes')

    def test_failure_propagates(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}),patch(
                'rec_isolated_application_probe.exercise',side_effect=ValueError('synthetic')):
            with self.assertRaises(ValueError):
                probe(business=True)
