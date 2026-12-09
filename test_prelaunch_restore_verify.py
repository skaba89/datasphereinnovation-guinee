import hashlib
import sqlite3
import unittest
import tempfile
from pathlib import Path
from contextlib import closing
from cryptography.fernet import Fernet
from prelaunch_restore_verify import verify

class RestoreTests(unittest.TestCase):
    def test_real_encrypted_sqlite(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"sample.sqlite3"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY)")
                db.execute("INSERT INTO sample VALUES (1)")
                db.commit()
            raw=path.read_bytes()
        key=Fernet.generate_key()
        blob=Fernet(key).encrypt(raw)
        digest=hashlib.sha256(blob).hexdigest()
        self.assertEqual(verify(blob,key,digest,1)["table_count"],1)
        self.assertFalse(verify(blob,key,digest,1)["remote_provenance_verified"])
        with self.assertRaises(ValueError): verify(blob+b"x",key,digest,1)
        with self.assertRaises(ValueError): verify(blob,key,digest,2)
