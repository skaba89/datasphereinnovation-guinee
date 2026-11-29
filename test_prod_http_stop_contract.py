import signal
import threading
import unittest
from unittest.mock import Mock
from prod_private_http_lifecycle import serve_until_stopped,termination_event

class HttpStopContractTests(unittest.TestCase):
    def test_stop_before_serving(self):
        stop=threading.Event()
        stop.set()
        http=Mock()
        serve_until_stopped(http,stop)
        http.handle_request.assert_not_called()
    def test_stop_after_one_request(self):
        stop=threading.Event()
        http=Mock()
        http.handle_request.side_effect=stop.set
        serve_until_stopped(http,stop)
        http.handle_request.assert_called_once()
    def test_signal_handlers_restored(self):
        before={s:signal.getsignal(s) for s in (signal.SIGTERM,signal.SIGINT)}
        with termination_event() as stop:
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM,None)
            self.assertTrue(stop.is_set())
        self.assertEqual(before,{s:signal.getsignal(s) for s in before})
