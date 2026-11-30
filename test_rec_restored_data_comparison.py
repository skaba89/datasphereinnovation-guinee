import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_restored_data_comparison import review

class RestoredComparisonTests(unittest.TestCase):
    def test_equal_and_changed(self):
        with tempfile.TemporaryDirectory() as folder:
            a,b=[Path(folder).resolve()/n for n in ('a.db','b.db')]
            for p in (a,b):
                with closing(sqlite3.connect(p)) as db:
                    db.executescript('CREATE TABLE records(id INTEGER PRIMARY KEY); INSERT INTO records VALUES(1);')
                    db.commit()
                p.chmod(0o600)
            self.assertEqual(review(a,b)['status'],'PASS')
            self.assertFalse(review(a,b)['row_content_verified'])
            self.assertEqual(review(a,a)['status'],'BLOCKED')
            with closing(sqlite3.connect(b)) as db:
                db.execute('INSERT INTO records VALUES(2)')
                db.commit()
            self.assertEqual(review(a,b)['status'],'BLOCKED')
