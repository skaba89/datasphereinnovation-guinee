"""Private PROD volumes accept the write-ahead log an abrupt stop leaves, and nothing else."""
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path

import prod_private_data_lifecycle as lifecycle
import prod_private_named_volume as named
import prod_private_volume_init as volume

# A writer killed without closing: one committed row, then one still open.
WRITER = '''
import os, signal, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
assert db.execute('PRAGMA journal_mode=WAL').fetchone() == ('wal',)
db.execute('PRAGMA synchronous=FULL')
add = "INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES(?,'n','o','e','COMMITTED','wal','m')"
db.execute(add, (sys.argv[2],))
db.commit()
db.execute(add.replace('COMMITTED', 'UNCOMMITTED'), (sys.argv[2] + '-open',))
os.kill(os.getpid(), signal.SIGKILL)
'''


@unittest.skipIf(os.getuid() == 0 or os.getgid() == 0, 'non-root operator required')
class WalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / 'data'
        self.data.mkdir(mode=0o700)
        self.db = self.data / 'requests.sqlite3'
        volume.initialize_isolated(self.data)

    def crash(self):
        code = subprocess.run([sys.executable, '-c', WRITER, str(self.db), uuid.uuid4().hex], timeout=60).returncode
        self.assertEqual(code, -signal.SIGKILL)
        self.assertTrue(Path(str(self.db) + '-wal').stat().st_size)

    def names(self):
        return {p.name for p in self.data.iterdir()}

    def actions(self):
        with closing(sqlite3.connect(self.db.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
            return db.execute("SELECT besoin FROM requests WHERE solution='wal'").fetchall()

    def test_committed_work_survives_an_abrupt_stop(self):
        self.crash()
        self.assertEqual(lifecycle.inspect(self.data)['status'], 'FAIL')  # never read around the log
        with volume.exclusive(self.data) as (path, _):
            self.assertTrue(lifecycle.settle_wal(path))
            self.assertEqual(lifecycle.inspect(path)['state'], 'EXISTING_SCHEMA')
        self.assertEqual(self.names(), {'requests.sqlite3'})
        self.assertEqual(self.actions(), [('COMMITTED',)])
        self.assertEqual(self.db.stat().st_mode & 0o777, 0o600)

    def test_entry_points_settle_first(self):
        self.crash()
        self.assertEqual(volume.initialize_isolated(self.data)['created'], False)
        self.crash()
        self.assertEqual(len(named.initialize_review(self.data, ['alice.example', 'bob.example'])), 2)
        self.crash()
        self.assertEqual(named.readiness(self.data)['checks']['named_admins'], 'PASS')
        self.assertEqual(self.actions(), [('COMMITTED',)] * 3)

    def test_nothing_is_written_without_a_log(self):
        before = self.db.read_bytes(), self.db.stat().st_mtime_ns
        self.assertFalse(lifecycle.settle_wal(self.data))
        self.assertEqual((self.db.read_bytes(), self.db.stat().st_mtime_ns), before)

    def refused(self):
        before = {p.name: p.read_bytes() for p in self.data.iterdir() if p.is_file()}
        with self.assertRaises((ValueError, sqlite3.Error)):
            lifecycle.settle_wal(self.data)
        self.assertEqual({p.name: p.read_bytes() for p in self.data.iterdir() if p.is_file()}, before)

    def test_foreign_log_is_refused(self):
        wal = Path(str(self.db) + '-wal')
        wal.write_bytes(b'foreign')
        wal.chmod(0o600)
        self.refused()

    def test_unsafe_or_unexpected_files_are_refused(self):
        self.crash()
        wal = Path(str(self.db) + '-wal')
        wal.chmod(0o644)
        self.refused()
        wal.chmod(0o600)
        os.link(wal, self.data.parent / 'alias')
        self.refused()
        (self.data.parent / 'alias').unlink()
        extra = self.data / 'requests.sqlite3-journal'
        extra.touch(mode=0o600)
        self.refused()
        extra.unlink()
        self.db.rename(self.data.parent / 'moved')
        self.refused()

    def test_log_still_in_use_is_refused(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) "
                       "VALUES('open','n','o','e','OPEN','wal','m')")
            with self.assertRaises((ValueError, sqlite3.Error)):
                lifecycle.settle_wal(self.data)
            db.commit()
        self.assertEqual(self.actions(), [('OPEN',)])

    def test_return_to_the_rollback_journal(self):
        self.crash()
        lifecycle.settle_wal(self.data)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode=DELETE').fetchone(), ('delete',))
        self.assertEqual(self.db.read_bytes()[18:20], b'\1\1')
        self.assertEqual(lifecycle.inspect(self.data)['state'], 'EXISTING_SCHEMA')
        self.assertEqual(self.actions(), [('COMMITTED',)])


if __name__ == '__main__':
    unittest.main()
