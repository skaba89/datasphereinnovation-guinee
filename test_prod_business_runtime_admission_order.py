import unittest
from contextlib import contextmanager
from unittest.mock import patch,Mock
from prod_private_business_runtime import run

@contextmanager
def context(value):
    yield value

class BusinessAdmissionOrderTests(unittest.TestCase):
    def test_rejected_local_preflight_never_listens(self):
        with patch.dict('prod_private_business_runtime.os.environ',{'DSIG_ENV':'PROD'},clear=True), patch('prod_private_business_runtime.server.ADMIN_TOKEN',None), patch('prod_private_business_runtime.server.DB','db'), patch('prod_private_business_runtime.preflight.DB','db'), patch('prod_private_business_runtime.lifecycle.termination_event',return_value=context(Mock())), patch('prod_private_business_runtime.material.load',return_value={}), patch('prod_private_business_runtime.preflight.locked_local_preflight',return_value=context({'status':'FAIL'})), patch('prod_private_business_runtime.lifecycle.listener') as listener, patch('prod_private_business_runtime.channel.runtime_connection') as conn:
            with self.assertRaises(ValueError):
                run()
            listener.assert_not_called()
            conn.assert_not_called()
    def test_bootstrap_token_never_admitted(self):
        with patch.dict('prod_private_business_runtime.os.environ',{'DSIG_ENV':'PROD','DSIG_ADMIN_TOKEN':'synthetic'},clear=True), patch('prod_private_business_runtime.material.load') as load:
            with self.assertRaises(ValueError):
                run()
            load.assert_not_called()
