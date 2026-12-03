"""Synthetic rotation rehearsal: no live keys, services or archives."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
import operations


class BackupRotationRehearsal(unittest.TestCase):
    def test_rotation_preserves_history_and_database(self):
        old = Fernet(Fernet.generate_key())
        new = Fernet(Fernet.generate_key())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = root / 'synthetic.sqlite3'
            with sqlite3.connect(db) as conn:
                conn.execute('CREATE TABLE sample (id INTEGER PRIMARY KEY, label TEXT)')
                conn.execute("INSERT INTO sample VALUES (1, 'synthetic')")
            original = db.read_bytes()
            historic = root / 'historic.dsigbak'
            rotated = root / 'rotated.dsigbak'
            operations.write_new(historic, old.encrypt(original))
            before = historic.read_bytes()
            operations.write_new(rotated, new.encrypt(operations.decrypt(before, old)))
            self.assertEqual(operations.decrypt(rotated.read_bytes(), new), original)
            self.assertEqual(operations.decrypt(historic.read_bytes(), old), original)
            self.assertEqual(historic.read_bytes(), before)
            with self.assertRaises(ValueError):
                operations.decrypt(before, new)
            with self.assertRaises(ValueError):
                operations.decrypt(rotated.read_bytes(), old)
            with self.assertRaises(FileExistsError):
                operations.write_new(historic, b'overwrite')
            self.assertEqual(historic.read_bytes(), before)
            restored = root / 'restored.sqlite3'
            operations.write_new(restored, operations.decrypt(rotated.read_bytes(), new))
            with sqlite3.connect(restored) as conn:
                self.assertEqual(conn.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
                self.assertEqual(conn.execute('SELECT * FROM sample').fetchall(), [(1, 'synthetic')])

    def test_corruption_rejected(self):
        key = Fernet(Fernet.generate_key())
        token = key.encrypt(b'synthetic')
        with self.assertRaises(ValueError):
            operations.decrypt(b'!' + token[1:-8], key)
