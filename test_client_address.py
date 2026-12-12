"""Rate limits count visitors behind the trusted proxy, never the proxy itself or a forged header."""
import os
import tempfile
import threading
import unittest
from email.message import Message
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import accounts
import authentication
import server


def handler(*forwarded, peer='172.20.0.2'):
    headers = Message()
    for value in forwarded:
        headers.add_header('X-Forwarded-For', value)
    return type('H', (), dict(client_address=(peer, 1), headers=headers))()


class AddressTests(unittest.TestCase):
    def check(self, hops, expected, *forwarded):
        with patch.dict(os.environ, {'DSIG_TRUSTED_HOPS': hops}):
            self.assertEqual(accounts.client_address(handler(*forwarded)), expected)

    def test_header_ignored_without_a_declared_proxy(self):
        with patch.dict(os.environ):
            os.environ.pop('DSIG_TRUSTED_HOPS', None)
            os.environ['DSIG_CONTAINER'] = '0'
            self.assertEqual(accounts.client_address(handler('203.0.113.7')), '172.20.0.2')
            # No new variable in the image: PROD identity checks refuse unknown DSIG_ names.
            os.environ['DSIG_CONTAINER'] = '1'
            self.assertEqual(accounts.client_address(handler('1.1.1.1, 203.0.113.7')), '203.0.113.7')
        for hops in ('0', '', '-1', '9', 'x', '1 '):
            self.check(hops, '172.20.0.2', '203.0.113.7')

    def test_only_the_trusted_hop_is_read(self):
        self.check('1', '203.0.113.7', '1.1.1.1, 203.0.113.7')
        self.check('1', '203.0.113.7', '1.1.1.1', '203.0.113.7')
        self.check('2', '203.0.113.7', '1.1.1.1, 203.0.113.7, 10.0.0.2')

    def test_unusable_value_falls_back_to_the_peer(self):
        for value in ('', 'unknown', '203.0.113.7,', '203.0.113.7:80', 'x' * 5000):
            self.check('1', '172.20.0.2', value)
        self.check('1', '172.20.0.2')
        self.check('2', '172.20.0.2', '203.0.113.7')

    def test_ipv6_visitor_is_counted_by_network(self):
        self.check('1', '2001:db8:1:2::/64', '2001:db8:1:2:aaaa::1')
        self.check('1', '2001:db8:1:2::/64', '2001:db8:1:2:bbbb::2')
        self.check('1', '203.0.113.7', '::ffff:203.0.113.7')


class LoginLimitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for patcher in (patch.object(server, 'DB', Path(temp.name) / 'r.sqlite3'),
                        patch.dict(os.environ, {'DSIG_TRUSTED_HOPS': '1'}),
                        patch.object(authentication, 'ATTEMPTS', {}), patch.object(server, 'RATE', type(server.RATE)(list))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def login(self, forwarded):
        c = HTTPConnection('127.0.0.1', self.httpd.server_port, timeout=20)
        try:
            c.request('POST', '/api/auth/login', b'{"username":"nobody","password":"wrong-password","otp":""}',
                      {'Content-Type': 'application/json', 'X-Forwarded-For': forwarded})
            return c.getresponse().status
        finally:
            c.close()

    def test_one_visitor_cannot_lock_out_the_others(self):
        # The first value is forged on every request; the proxy appends the real address.
        codes = [self.login('198.51.100.%d, 203.0.113.7' % i) for i in range(11)]
        self.assertEqual(codes, [401] * 10 + [429])
        self.assertEqual(self.login('203.0.113.8'), 401)


if __name__ == '__main__':
    unittest.main()
