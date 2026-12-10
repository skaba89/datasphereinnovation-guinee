import os
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/"scripts"))
from rec_alert_outbox import open_db

class OutboxStorageTests(unittest.TestCase):
    def test_refuse_hardlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with closing(open_db(root)):
                pass
            os.link(root/"outbox.sqlite3",root/"alias")
            with self.assertRaises(ValueError):
                open_db(root)
