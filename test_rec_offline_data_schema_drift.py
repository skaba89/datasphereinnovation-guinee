import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_offline_row_content import review

class OfflineSchemaDriftTests(unittest.TestCase):
    def test_index_and_schema_drift(self):
        with tempfile.TemporaryDirectory() as folder:
            a,b=[Path(folder).resolve()/n for n in ('a.db','b.db')]
            for p in (a,b):
                with closing(sqlite3.connect(p)) as db:
                    db.executescript('CREATE TABLE t(id INTEGER PRIMARY KEY,v TEXT); INSERT INTO t VALUES(1,\'value\');')
                    db.commit()
                p.chmod(0o600)
            self.assertEqual(review(a,b)['status'],'PASS')
            with closing(sqlite3.connect(b)) as db:
                db.execute('CREATE INDEX idx_v ON t(v)')
                db.commit()
            self.assertEqual(review(a,b)['status'],'BLOCKED')
            with closing(sqlite3.connect(b)) as db:
                db.execute('DROP INDEX idx_v')
                db.commit()
            self.assertEqual(review(a,b)['status'],'PASS')
