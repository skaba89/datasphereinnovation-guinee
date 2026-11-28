import os
import unittest
from unittest.mock import patch
from rec_isolated_application_probe import probe


class ContractMissionQualificationTests(unittest.TestCase):
    def test_real_http_contract_mission_activity(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe(business=True)
        self.assertEqual(result['status'],'PASS')
        for key in ('contract_registration','contract_version_protection',
                    'mission_creation','mission_duplicate_refused',
                    'activity_approval','mission_arithmetic'):
            self.assertIs(result[key],True)
        self.assertFalse(result['activation_executed'])

    def test_default_contract_unchanged(self):
        with patch.dict(os.environ,{'DSIG_ENV':'REC'}):
            result=probe()
        self.assertEqual(result['status'],'PASS')
        self.assertNotIn('mission_creation',result)
