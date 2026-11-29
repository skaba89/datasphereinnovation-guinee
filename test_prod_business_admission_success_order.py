import unittest
from contextlib import contextmanager
from threading import Event
from unittest.mock import patch
from prod_private_business_runtime import run

class BusinessAdmissionSuccessTests(unittest.TestCase):
    def test_listener_inside_volume_lock(self):
        events=[]
        @contextmanager
        def phase(name,value):
            events.append(name+'-enter')
            try:
                yield value
            finally:
                events.append(name+'-exit')
        def verify(**kwargs):
            events.append('verify')
            return {'status':'PASS'}
        def exchange(*args,**kwargs):
            events.append('exchange')
            return {'status':'PASS'}
        with patch.dict('prod_private_business_runtime.os.environ',{'DSIG_ENV':'PROD'},clear=True), patch('prod_private_business_runtime.server.ADMIN_TOKEN',None), patch('prod_private_business_runtime.server.DB','db'), patch('prod_private_business_runtime.preflight.DB','db'), patch('prod_private_business_runtime.lifecycle.termination_event',return_value=phase('signals',Event())), patch('prod_private_business_runtime.material.load',return_value={}), patch('prod_private_business_runtime.preflight.locked_local_preflight',return_value=phase('volume',{'status':'PASS'})), patch('prod_private_business_runtime.contract.verify',side_effect=verify), patch('prod_private_business_runtime.channel.runtime_connection',return_value=phase('socket',object())), patch('prod_private_business_runtime.transport.recipient_exchange',side_effect=exchange), patch('prod_private_business_runtime.lifecycle.listener',return_value=phase('http',object())) as listener, patch('prod_private_business_runtime.lifecycle.serve_until_stopped',side_effect=lambda *a:events.append('serve')):
            run()
            listener.assert_called_once_with(('0.0.0.0',8080))
        self.assertEqual(events,['signals-enter','volume-enter','verify','socket-enter','exchange','socket-exit','verify','http-enter','serve','http-exit','volume-exit','signals-exit'])
