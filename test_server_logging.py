"""Request logs are structured and never echo what a client sent."""
import io
import json
import os
import socket
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import server


class LoggingTests(unittest.TestCase):
    def exchange(self, raw):
        with tempfile.TemporaryDirectory() as root, patch.object(server, 'DB', Path(root) / 'x.sqlite3'), \
                patch.dict(os.environ, {'DSIG_HTTPS_ORIGIN': ''}), redirect_stderr(io.StringIO()) as log:
            server.connect().close()
            httpd = server.BoundedHTTPServer(('127.0.0.1', 0), server.Handler)
            thread = threading.Thread(target=httpd.serve_forever)
            thread.start()
            try:
                with socket.create_connection(httpd.server_address, timeout=5) as s:
                    s.sendall(raw)
                    s.shutdown(socket.SHUT_WR)
                    while s.recv(4096):
                        pass
            finally:
                httpd.shutdown()
                thread.join()
                httpd.server_close()
            return log.getvalue()

    def test_client_input_is_never_logged(self):
        for raw in (b'SECRETMARK / HTTP/1.1\r\nHost: x\r\n\r\n', b'GET /?token=SECRETMARK HTTP/9.9\r\n\r\n',
                    b'GET /a?token=SECRETMARK HTTP/1.1 extra\r\n\r\n', b'SECRETMARK\r\n\r\n',
                    b'GET /?token=SECRETMARK HTTP/1.1\r\nHost: x\r\nCookie: a=SECRETMARK\r\n\r\n',
                    b'GET /SECRETMARK.html HTTP/1.1\r\nHost: x\r\n\r\n'):
            log = self.exchange(raw)
            self.assertNotIn('SECRETMARK', log, raw)
            self.assertNotIn('127.0.0.1', log, raw)

    def test_structured_line(self):
        row = json.loads(self.exchange(b'GET /api/health HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n').strip())
        self.assertEqual({k: row[k] for k in ('event', 'method', 'status')},
                         dict(event='request', method='GET', status='200'))
        self.assertRegex(row['time'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')

    def test_internal_error_logs_only_its_type(self):
        def broken(self):
            raise LookupError('SECRETMARK')
        with patch.object(server.Handler, 'do_GET', broken):
            log = self.exchange(b'GET / HTTP/1.1\r\nHost: x\r\n\r\n')
        self.assertNotIn('SECRETMARK', log)
        self.assertNotIn('127.0.0.1', log)
        self.assertEqual(json.loads(log.strip())['error'], 'LookupError')


if __name__ == '__main__':
    unittest.main()
