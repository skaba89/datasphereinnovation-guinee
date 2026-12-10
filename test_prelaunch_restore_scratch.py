import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from cryptography.fernet import Fernet
from prelaunch_restore_verify import verify

class ScratchTests(unittest.TestCase):
    def test_private_scratch_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"source.sqlite3"
            scratch=root/"scratch"
            scratch.mkdir(mode=0o700)
            with closing(sqlite3.connect(source)) as db:
                db.execute("CREATE TABLE sample(id INTEGER)")
                db.commit()
            key=Fernet.generate_key()
            blob=Fernet(key).encrypt(source.read_bytes())
            digest=hashlib.sha256(blob).hexdigest()
            self.assertEqual(verify(blob,key,digest,1,scratch_dir=scratch)["status"],"PASS")
            self.assertEqual(list(scratch.iterdir()),[])
            with self.assertRaises(ValueError): verify(blob,key,digest,2,scratch_dir=scratch)
            self.assertEqual(list(scratch.iterdir()),[])
            scratch.chmod(0o755)
            with self.assertRaises(ValueError): verify(blob,key,digest,1,scratch_dir=scratch)
