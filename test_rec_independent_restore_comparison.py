import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_independent_restore_comparison import fingerprint,review

class RestoreComparisonTests(unittest.TestCase):
    def test_pinned_files(self):
        with tempfile.TemporaryDirectory() as folder:
            a,b=[Path(folder).resolve()/n for n in ('a.db','b.db')]
            for p in (a,b):
                with closing(sqlite3.connect(p)) as db:
                    db.executescript('CREATE TABLE t(v); INSERT INTO t VALUES(1);')
                    db.commit()
                p.chmod(0o600)
            args=dict(expected_source_sha256=fingerprint(a),expected_target_sha256=fingerprint(b))
            self.assertEqual(review(a,b,**args)['status'],'PASS')
            args['expected_target_sha256']='0'*64
            self.assertEqual(review(a,b,**args)['status'],'BLOCKED')
