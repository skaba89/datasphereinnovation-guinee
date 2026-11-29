import unittest
from contextlib import nullcontext
from threading import Event
from unittest.mock import patch
from prod_private_business_runtime import run

class BusinessHandoffExpiryTests(unittest.TestCase):
    def scenario(self,receipt,verification):
        with patch.dict('prod_private_business_runtime.os.environ',{'DSIG_ENV':'PROD'},clear=True), patch('prod_private_business_runtime.server.ADMIN_TOKEN',None), patch('prod_private_business_runtime.server.DB','db'), patch('prod_private_business_runtime.preflight.DB','db'), patch('prod_private_business_runtime.lifecycle.termination_event',return_value=nullcontext(Event())), patch('prod_private_business_runtime.material.load',return_value={}), patch('prod_private_business_runtime.preflight.locked_local_preflight',return_value=nullcontext({'status':'PASS'})), patch('prod_private_business_runtime.contract.verify',side_effect=[{'status':x} for x in verification]), patch('prod_private_business_runtime.channel.runtime_connection',return_value=nullcontext(object())), patch('prod_private_business_runtime.transport.recipient_exchange',return_value={'status':receipt}), patch('prod_private_business_runtime.lifecycle.listener') as listener:
            with self.assertRaises(ValueError):
                run()
            listener.assert_not_called()
    def test_rejected_handoff(self):
        self.scenario('FAIL',['PASS'])
    def test_expired_after_handoff(self):
        self.scenario('PASS',['PASS','FAIL'])
