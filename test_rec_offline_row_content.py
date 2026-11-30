import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_offline_row_content import review,encode

class OfflineContentTests(unittest.TestCase):
    def test_equal_counts_different_content(self):
        with tempfile.TemporaryDirectory() as folder:
            a,b=[Path(folder).resolve()/n for n in ('a.db','b.db')]
            for p in (a,b):
                with closing(sqlite3.connect(p)) as db:
                    db.executescript("CREATE TABLE t(v); INSERT INTO t VALUES('alpha'),('beta'),('beta');")
                    db.commit()
                p.chmod(0o600)
            self.assertEqual(review(a,b)['status'],'PASS')
            with closing(sqlite3.connect(b)) as db:
                db.execute("UPDATE t SET v='gamma' WHERE v='alpha'")
                db.commit()
            self.assertEqual(review(a,b)['status'],'BLOCKED')
    def test_type_and_boundary(self):
        self.assertNotEqual(encode(1),encode('1'))
        self.assertNotEqual(encode(None),encode(b''))
        self.assertNotEqual(encode('a')+encode('bc'),encode('ab')+encode('c'))
