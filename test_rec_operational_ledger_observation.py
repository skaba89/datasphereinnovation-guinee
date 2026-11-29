import unittest
import test_rec_operational_consumption as fixtures
from rec_operational_ledger_observation import review

class LedgerObservationTests(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.OperationalConsumptionTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.e=self.f.envelope()
    def observe(self,**changes):
        args=dict(approved_pin=self.f.pin,rehearsal_pin='9'*64,expected=self.f.expected)
        args.update(changes)
        r=review(self.f.path,self.e,self.f.public,**args)
        self.assertFalse(r['operational_permit'])
        self.assertFalse(r['nonce_consumed_again'])
        return r
    def test_observation_does_not_consume(self):
        self.assertEqual(self.observe()['status'],'BLOCKED')
        self.assertEqual(self.f.count(),0)
        self.assertEqual(self.f.call(self.e)['status'],'PASS')
        self.assertEqual(self.observe()['status'],'PASS')
        self.assertEqual(self.observe()['status'],'PASS')
        self.assertEqual(self.f.count(),1)
    def test_wrong_pin(self):
        self.assertEqual(self.f.call(self.e)['status'],'PASS')
        self.assertEqual(self.observe(approved_pin='0'*64)['status'],'BLOCKED')
