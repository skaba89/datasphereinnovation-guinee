"""Opt-in WAL: start-up switch, return to a single file, abrupt stop, and self-contained backups."""
import io
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet

import operations
import server

ROOT = Path(__file__).resolve().parent
# Commits rows one by one, announces each commit, and never closes its connection.
WRITER = '''
import sys, server
db = server.connect()
db.execute('CREATE TABLE IF NOT EXISTS proof(n INTEGER PRIMARY KEY)'); db.commit()
n = db.execute('SELECT coalesce(max(n),0) FROM proof').fetchone()[0]
while True:
    n += 1
    db.execute('INSERT INTO proof VALUES(?)', (n,)); db.commit()
    print(n, flush=True)
'''


class JournalModeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'a.sqlite3'
        self.wal, self.shm = Path(str(self.path) + '-wal'), Path(str(self.path) + '-shm')

    def start(self, value):
        """What server start-up does, with DSIG_SQLITE_WAL set to value (None: absent)."""
        self.log = io.StringIO()
        with patch.dict(os.environ), redirect_stderr(self.log):
            os.environ.pop('DSIG_SQLITE_WAL', None)
            if value is not None:
                os.environ['DSIG_SQLITE_WAL'] = value
            return server.apply_journal_mode(self.path)

    def stored(self, path=None):
        with closing(sqlite3.connect(path or self.path)) as db:
            return db.execute('PRAGMA journal_mode').fetchone()[0]

    def test_off_unless_exactly_enabled(self):
        for value in (None, '', '0', 'true'):
            with self.subTest(value=value):
                self.assertEqual(self.start(value), 'delete')
                self.assertEqual(self.log.getvalue(), '')
        self.assertEqual(self.stored(), 'delete')

    def test_enabled_mode_is_shared_and_writes_stay_synchronous(self):
        self.assertEqual(self.start('1'), 'wal')
        self.assertIn('"current": "wal"', self.log.getvalue())
        with closing(server.connect(self.path)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
            self.assertEqual(db.execute('PRAGMA synchronous').fetchone()[0], 2)
            db.execute('CREATE TABLE proof(n)')
            for file in (self.path, self.wal, self.shm):
                self.assertEqual(file.stat().st_mode & 0o077, 0, file.name)

    def test_reader_is_not_blocked_by_a_writer(self):
        self.start('1')
        with closing(server.connect(self.path)) as writer, closing(server.connect(self.path)) as reader:
            writer.execute('CREATE TABLE proof(n)')
            writer.commit()
            writer.execute('BEGIN EXCLUSIVE')
            writer.execute('INSERT INTO proof VALUES(1)')
            reader.execute('PRAGMA busy_timeout=0')
            self.assertEqual(reader.execute('SELECT count(*) FROM proof').fetchone(), (0,))
            writer.commit()
            self.assertEqual(reader.execute('SELECT count(*) FROM proof').fetchone(), (1,))

    def test_return_to_one_file_keeps_every_row(self):
        self.start('1')
        with closing(server.connect(self.path)) as db:
            db.execute('CREATE TABLE proof(n)')
            db.executemany('INSERT INTO proof VALUES(?)', ((n,) for n in range(500)))
            db.commit()
        self.assertEqual(self.start(None), 'delete')
        self.assertFalse(self.wal.exists() or self.shm.exists())
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM proof').fetchone(), (500,))
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))

    def test_return_refused_while_in_use_is_logged_and_harmless(self):
        self.start('1')
        real = sqlite3.connect
        with closing(real(self.path)) as other:
            other.execute('BEGIN')
            other.execute('SELECT count(*) FROM requests').fetchone()
            with patch.object(server.sqlite3, 'connect', lambda target, timeout: real(target, timeout=0.1)):
                self.assertEqual(self.start(None), 'wal')
            self.assertIn('"wanted": "delete", "current": "wal"', self.log.getvalue())
        self.assertEqual(self.start(None), 'delete')

    def kill_while_writing(self, rows):
        env = {**os.environ, 'DSIG_DB': str(self.path), 'PYTHONPATH': str(ROOT)}
        with subprocess.Popen([sys.executable, '-c', WRITER], env=env, stdout=subprocess.PIPE, text=True) as child:
            guard = threading.Timer(60, child.kill)
            guard.start()
            confirmed = 0
            try:
                while confirmed < rows:
                    line = child.stdout.readline()
                    self.assertTrue(line, 'writer stopped early')
                    confirmed = int(line)
            finally:
                child.send_signal(signal.SIGKILL)
                guard.cancel()
            # Only complete lines: a commit may have been announced between the last read and the kill.
            rest = [int(line) for line in child.stdout.read().splitlines(True) if line.endswith('\n')]
        return max([confirmed, *rest])

    def test_abrupt_stop_keeps_every_confirmed_write(self):
        for after in ('1', None):
            with self.subTest(restart_with=after):
                self.start('1')
                confirmed = self.kill_while_writing(50)
                self.assertGreater(self.wal.stat().st_size, 0, 'the stop must leave a log to recover')
                self.start(after)
                with closing(server.connect(self.path)) as db:
                    rows = [row[0] for row in db.execute('SELECT n FROM proof ORDER BY n')]
                    self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
                self.assertGreaterEqual(len(rows), confirmed)
                self.assertEqual(rows, list(range(1, len(rows) + 1)))

    def test_backups_taken_from_a_live_log_are_single_files(self):
        self.start('1')
        plain, sealed, restored = (self.root / name for name in ('plain.sqlite3', 'sealed.bin', 'restored.sqlite3'))
        with closing(server.connect(self.path)) as live, patch.dict(os.environ, DSIG_BACKUP_KEY=Fernet.generate_key().decode()):
            live.execute('CREATE TABLE proof(n)')
            live.execute('INSERT INTO proof VALUES(7)')
            live.commit()
            self.assertGreater(self.wal.stat().st_size, 0)
            self.assertTrue(operations.ready(self.path))
            with patch.object(server, 'DB', self.path):
                server.backup_database(plain)
            operations.encrypted_backup(self.path, sealed, self.root / 'dist')
            operations.restore_isolated(sealed, restored, self.path, self.root / 'dist')
        for copy in (plain, restored):
            with self.subTest(copy=copy.name):
                # Header bytes 18 and 19: 1 is a rollback journal, 2 is WAL.
                self.assertEqual(copy.read_bytes()[18:20], b'\x01\x01')
                with closing(sqlite3.connect(copy.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
                    self.assertEqual(db.execute('SELECT n FROM proof').fetchone(), (7,))
        self.assertEqual(self.stored(), 'wal')


if __name__ == '__main__':
    unittest.main()
