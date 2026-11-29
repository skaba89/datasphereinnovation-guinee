import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_operational_ledger import initialize,FILENAME,SCHEMA

class OperationalLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.root.chmod(0o700)
        self.path=self.root/FILENAME

    def test_private_schema(self):
        initialize(self.path)
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone(),(1,))
            self.assertEqual(db.execute('SELECT sql FROM sqlite_master WHERE name=?',('rec_operational_consumed',)).fetchone(),(SCHEMA,))
            self.assertEqual(db.execute('SELECT count(*) FROM rec_operational_consumed').fetchone(),(0,))

    def test_no_reset(self):
        initialize(self.path)
        before=self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            initialize(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_rehearsal_path_rejected(self):
        with self.assertRaises(ValueError):
            initialize(self.root/'rec-rehearsal-ledger.sqlite3')

    def test_symlink_rejected(self):
        target=self.root/'other'
        target.write_bytes(b'unchanged')
        self.path.symlink_to(target)
        with self.assertRaises(ValueError):
            initialize(self.path)
        self.assertEqual(target.read_bytes(),b'unchanged')
