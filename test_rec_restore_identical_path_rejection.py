import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from rec_independent_restore_comparison import fingerprint,review

class RestoreSelfComparisonTests(unittest.TestCase):
    def test_same_file_is_not_independent_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder).resolve()/'db.sqlite3'
            with closing(sqlite3.connect(p)) as db:
                db.execute('CREATE TABLE t(v)')
                db.commit()
            p.chmod(0o600)
            h=fingerprint(p)
            r=review(p,p,expected_source_sha256=h,expected_target_sha256=h)
            self.assertEqual(r['status'],'BLOCKED')
            self.assertFalse(r['archive_provenance_verified'])
