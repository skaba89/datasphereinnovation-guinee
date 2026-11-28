import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rec_isolated_application_probe import probe


class IsolatedApplicationProbeTests(unittest.TestCase):
    def test_real_loopback_and_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            active=Path(directory)/'existing.sqlite3'
            active.write_bytes(b'untouched')
            with patch.dict(os.environ,{'DSIG_ENV':'REC','DSIG_DB':str(active)}):
                result=probe()
            self.assertEqual(result['status'],'PASS')
            for key in ('health','ready','schema','sqlite_integrity','synthetic_data_only'):
                self.assertIs(result[key],True)
            self.assertFalse(result['production_authorized'])
            self.assertFalse(result['activation_executed'])
            self.assertEqual(active.read_bytes(),b'untouched')

    def test_prod_rejected(self):
        with patch.dict(os.environ,{'DSIG_ENV':'PROD'}):
            with self.assertRaises(ValueError):
                probe()

    def test_missing_environment_rejected(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):
                probe()

    def test_invalid_schema_rejected(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}), patch(
                'rec_isolated_application_probe.verify',side_effect=ValueError('synthetic failure')):
            with self.assertRaises(ValueError):
                probe()
