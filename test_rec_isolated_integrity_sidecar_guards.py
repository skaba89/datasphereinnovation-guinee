import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_isolated_sqlite_integrity import review

class OfflineSidecarTests(unittest.TestCase):
    def test_sidecars_and_permissions(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder).resolve()/'restored.db'
            with closing(sqlite3.connect(p)) as db:
                db.execute('CREATE TABLE data(id INTEGER PRIMARY KEY)')
                db.commit()
            p.chmod(0o600)
            self.assertEqual(review(p)['status'],'PASS')
            for suffix in ('-wal','-shm','-journal'):
                with self.subTest(suffix=suffix):
                    side=Path(str(p)+suffix)
                    side.touch()
                    self.assertEqual(review(p)['status'],'BLOCKED')
                    side.unlink()
            p.chmod(0o644)
            self.assertEqual(review(p)['status'],'BLOCKED')
            p.chmod(0o600)
            self.assertEqual(review(p)['status'],'PASS')
