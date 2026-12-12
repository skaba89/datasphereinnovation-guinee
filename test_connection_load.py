"""Schema setup once per database state, and an explicit answer when every handler is busy."""
import io
import json
import os
import socket
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing, redirect_stderr
from pathlib import Path
from unittest.mock import patch

import server


class SchemaOnceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'a.sqlite3'

    def runs(self, path=None):
        with patch.object(server, 'ensure_schema', wraps=server.ensure_schema) as setup:
            server.connect(path or self.path).close()
        return setup.call_count

    def test_once_per_database(self):
        self.assertEqual([self.runs(), self.runs(), self.runs(self.root / 'b.sqlite3'), self.runs()], [1, 0, 1, 0])

    def test_altered_database_is_completed_again(self):
        self.runs()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('DROP TABLE credit_notes')
        self.assertEqual(self.runs(), 1)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM credit_notes').fetchone(), (0,))

    def test_replaced_database_is_completed_again(self):
        self.runs()
        with closing(sqlite3.connect(self.root / 'older.sqlite3')) as db:
            db.execute('CREATE TABLE restored(x)')
        os.replace(self.root / 'older.sqlite3', self.path)
        self.assertEqual(self.runs(), 1)
        self.path.unlink()
        self.assertEqual(self.runs(), 1)

    def test_failed_setup_is_not_remembered(self):
        with patch.object(server, 'ensure_schema', side_effect=sqlite3.OperationalError('locked')), self.assertRaises(sqlite3.OperationalError):
            server.connect(self.path)
        self.assertEqual(self.runs(), 1)


class BusyServerTests(unittest.TestCase):
    def setUp(self):
        self.release, self.entered = threading.Event(), threading.Event()
        test = self

        class Handler(server.Handler):
            def do_GET(self):
                test.entered.set()
                test.release.wait(10)
                self.json_response(200, {'ok': True})

            def log_message(self, *_):
                pass
        self.http = server.BoundedHTTPServer(('127.0.0.1', 0), Handler)
        self.http.slots, self.http.wait = threading.BoundedSemaphore(1), 0.2
        thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.release.set(), self.http.shutdown(), thread.join(), self.http.server_close()))

    def open(self):
        client = socket.create_connection(self.http.server_address, timeout=10)
        self.addCleanup(client.close)
        client.sendall(b'GET /healthz HTTP/1.0\r\nHost: localhost\r\n\r\n')
        return client

    def read(self, client):
        data = b''
        while chunk := client.recv(65536):
            data += chunk
        return data

    def test_busy_then_available(self):
        log = io.StringIO()
        with redirect_stderr(log):
            first = self.open()
            self.assertTrue(self.entered.wait(5))
            for _ in range(2):
                head, body = self.read(self.open()).split(b'\r\n\r\n', 1)
                self.assertTrue(head.startswith(b'HTTP/1.1 503 '), head)
                self.assertIn(b'Retry-After: 2', head)
                self.assertEqual(json.loads(body), {'error': 'Service momentanément indisponible.'})
            self.release.set()
            self.assertIn(b' 200 ', self.read(first))
            # The client sees the end of the answer just before its handler is counted as free.
            self.assertTrue(self.http.slots.acquire(timeout=5))
            self.http.slots.release()
            self.assertIn(b' 200 ', self.read(self.open()))
        self.assertEqual(log.getvalue().count('server_busy'), 1)

    def test_short_burst_waits_for_a_handler(self):
        self.http.wait = 5
        first = self.open()
        self.assertTrue(self.entered.wait(5))
        second = self.open()
        self.release.set()
        self.assertIn(b' 200 ', self.read(first))
        self.assertIn(b' 200 ', self.read(second))


if __name__ == '__main__':
    unittest.main()
