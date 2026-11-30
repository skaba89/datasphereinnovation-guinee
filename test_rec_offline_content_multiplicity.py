import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_offline_row_content import review

class ContentMultiplicityTests(unittest.TestCase):
    def test_order_and_duplicates(self):
        with tempfile.TemporaryDirectory() as folder:
            a,b=[Path(folder).resolve()/n for n in ('a.db','b.db')]
            for p,values in ((a,[1,'1',None,b'x',1]),(b,[b'x',1,None,1,'1'])):
                with closing(sqlite3.connect(p)) as db:
                    db.execute('CREATE TABLE t(v)')
                    db.executemany('INSERT INTO t VALUES(?)',[(v,) for v in values])
                    db.commit()
                p.chmod(0o600)
            self.assertEqual(review(a,b)['status'],'PASS')
            with closing(sqlite3.connect(b)) as db:
                db.execute("UPDATE t SET v='1' WHERE rowid=(SELECT MIN(rowid) FROM t WHERE typeof(v)='integer')")
                db.commit()
            self.assertEqual(review(a,b)['status'],'BLOCKED')
