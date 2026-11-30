import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_isolated_sqlite_integrity import review

class IsolatedIntegrityTests(unittest.TestCase):
    def test_integrity_and_foreign_key_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder).resolve()/'restored.sqlite3'
            with closing(sqlite3.connect(p)) as db:
                db.executescript('CREATE TABLE parent(id INTEGER PRIMARY KEY); CREATE TABLE child(pid INTEGER REFERENCES parent(id));')
                db.commit()
                p.chmod(0o600)
                self.assertEqual(review(p)['status'],'PASS')
                db.execute('INSERT INTO child VALUES(99)')
                db.commit()
            self.assertEqual(review(p)['status'],'BLOCKED')
    def test_invalid_file(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder).resolve()/'restored.sqlite3'
            p.write_bytes(b'broken'*100)
            p.chmod(0o600)
            self.assertEqual(review(p)['status'],'BLOCKED')
