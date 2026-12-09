import hashlib
import sqlite3
import unittest
from cryptography.fernet import Fernet
from prelaunch_restore_verify import verify

class RestoreTests(unittest.TestCase):
    def test_real_encrypted_sqlite(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO sample VALUES (1)")
            raw=db.serialize()
        key=Fernet.generate_key()
        blob=Fernet(key).encrypt(raw)
        digest=hashlib.sha256(blob).hexdigest()
        self.assertEqual(verify(blob,key,digest,1)["table_count"],1)
        self.assertFalse(verify(blob,key,digest,1)["remote_provenance_verified"])
        with self.assertRaises(ValueError): verify(blob+b"x",key,digest,1)
        with self.assertRaises(ValueError): verify(blob,key,digest,2)
