"""Offline and synthetic observations only; no external DNS/TLS or Caddy changes."""
import ipaddress
import json
import ssl
import unittest
from unittest.mock import Mock, patch

import business_edge_review as review


class BusinessEdgeReviewTests(unittest.TestCase):
    def setUp(self):
        self.fixture = review.CANDIDATE.read_bytes()
        self.resolver = Mock(return_value=['8.8.8.8'])
        self.tls = Mock(return_value=True)

    def check(self, expected=None, observe=False):
        result = review.inspect(self.fixture, expected, observe=observe,
                                resolver=self.resolver, tls=self.tls)
        for flag in ('production_authorized', 'proxy_reloaded', 'dns_changed', 'tls_issued',
                     'caddy_adapted', 'caddy_runtime_validated'):
            self.assertFalse(result[flag])
        self.assertNotIn('8.8.8.8', json.dumps(result))
        return result

    def test_default_is_offline(self):
        self.assertEqual(self.check()['status'], 'PASS')
        self.resolver.assert_not_called()
        self.tls.assert_not_called()

    def test_refuse_modified_fixture(self):
        self.fixture = self.fixture.replace(b'respond "Production locked" 503',
                                            b'reverse_proxy 127.0.0.1:8080')
        self.assertEqual(self.check(['8.8.8.8'], True)['status'], 'FAIL')
        self.resolver.assert_not_called()
        self.tls.assert_not_called()

    def test_every_host_is_denied(self):
        self.assertIn(b'http://business-suite.invalid:18089, http://:18089 {', self.fixture)
        self.fixture = self.fixture.replace(b', http://:18089', b'')
        self.assertEqual(self.check()['status'], 'FAIL')

    def test_approved_dns_and_tls(self):
        result = self.check(['8.8.8.8'], True)
        self.assertEqual(result['status'], 'PASS')
        self.tls.assert_called_once_with(ipaddress.ip_address('8.8.8.8'))

    def test_dns_drift_blocks_tls(self):
        self.resolver.return_value = ['1.1.1.1', '8.8.8.8']
        result = self.check(['8.8.8.8'], True)
        self.assertEqual(result['checks']['dns_snapshot'], 'FAIL')
        self.tls.assert_not_called()

    def test_reject_unsafe_addresses_without_network(self):
        for addresses in ([], ['127.0.0.1'], ['10.0.0.1'], ['::1'], ['169.254.169.254'],
                          ['ff02::1'], ['::ffff:8.8.8.8'], ['invalid'], ['8.8.8.8']*2):
            with self.subTest(addresses=addresses):
                self.assertEqual(self.check(addresses, True)['status'], 'FAIL')
        self.resolver.assert_not_called()
        self.tls.assert_not_called()

    def test_dns_error(self):
        self.resolver.side_effect = OSError('private diagnostic')
        self.assertEqual(self.check(['8.8.8.8'], True)['status'], 'FAIL')
        self.tls.assert_not_called()

    def test_tls_verification_error(self):
        self.tls.side_effect = ssl.SSLCertVerificationError('private diagnostic')
        result = self.check(['8.8.8.8'], True)
        self.assertEqual(result['checks']['tls_snapshot'], 'FAIL')
        self.assertNotIn('private diagnostic', json.dumps(result))

    @patch('business_edge_review.ssl.create_default_context')
    @patch('business_edge_review.socket.create_connection')
    def test_tls_uses_pinned_address_and_exact_sni(self, connect, context):
        tls_context = context.return_value
        raw = connect.return_value.__enter__.return_value
        secured = tls_context.wrap_socket.return_value.__enter__.return_value
        secured.version.return_value = 'TLSv1.3'
        self.assertTrue(review.tls_observe(ipaddress.ip_address('8.8.8.8')))
        connect.assert_called_once_with(('8.8.8.8', 443), timeout=5)
        tls_context.wrap_socket.assert_called_once_with(raw, server_hostname=review.HOST)
        self.assertEqual(tls_context.minimum_version, ssl.TLSVersion.TLSv1_2)
