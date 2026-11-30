import unittest
from unittest.mock import Mock,patch
from rec_transaction_journal import digest
from rec_operational_http_readiness import review

class LoopbackReadinessTests(unittest.TestCase):
    def check(self,ready='ready',changed=False):
        g=('a'*64,'time')
        request=Mock(side_effect=[{'status':'ok'},{'status':ready}])
        with patch('rec_operational_http_readiness.generation',side_effect=[g,('b'*64,'time') if changed else g]):
            result=review({},expected_generation_sha256=digest(list(g)),request=request)
        self.assertFalse(result['business_validation_verified'])
        return result
    def test_ready(self):
        self.assertEqual(self.check()['status'],'PASS')
    def test_not_ready(self):
        self.assertEqual(self.check(ready='unavailable')['status'],'BLOCKED')
    def test_generation_change(self):
        self.assertEqual(self.check(changed=True)['status'],'BLOCKED')
