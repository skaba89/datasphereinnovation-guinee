import unittest
from rec_operational_consumption_fixture import rehearse

class ConsumptionFixtureTests(unittest.TestCase):
    def test_nominal(self):
        r=rehearse()
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(r['fixture_state'],'AUTHORIZED')
        self.assertTrue(r['replay_rejected'])
        self.assertFalse(r['operational_permit'])
    def test_interruption(self):
        r=rehearse(interrupt=True)
        self.assertEqual(r['status'],'BLOCKED')
        self.assertEqual(r['fixture_state'],'PREPARED')
        self.assertTrue(r['interruption_detected'])
        self.assertTrue(r['replay_rejected'])
        self.assertFalse(r['automatic_resume'])
    def test_invalid_selector(self):
        with self.assertRaises(ValueError):
            rehearse(interrupt='yes')
