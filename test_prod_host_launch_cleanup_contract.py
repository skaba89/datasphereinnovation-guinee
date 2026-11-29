import unittest
from unittest.mock import patch,MagicMock,Mock
from prod_private_host_orchestrator import exchange_prepared

class HostLaunchCleanupContractTests(unittest.TestCase):
    def test_start_failure_requests_pinned_cleanup(self):
        cid='a'*64
        start=Mock(side_effect=RuntimeError('synthetic start failure'))
        stop=Mock()
        with patch('prod_private_host_orchestrator.prepare',return_value=({'container_id':cid},{},{},b'public')), patch('prod_private_host_orchestrator.channel.host_listener'), patch('prod_private_host_orchestrator.published'):
            with self.assertRaises(RuntimeError):
                exchange_prepared(authority_path='unused',approved_pin='unused',approved_measurements={},measurement_inputs={},start_created=start,stop_failed=stop)
        start.assert_called_once_with(cid)
        stop.assert_called_once_with(cid)
    def test_prepare_failure_never_starts_or_stops(self):
        start,stop=Mock(),Mock()
        with patch('prod_private_host_orchestrator.prepare',side_effect=ValueError('synthetic rejection')):
            with self.assertRaises(ValueError):
                exchange_prepared(authority_path='unused',approved_pin='unused',approved_measurements={},measurement_inputs={},start_created=start,stop_failed=stop)
        start.assert_not_called()
        stop.assert_not_called()
