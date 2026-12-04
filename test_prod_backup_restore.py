"""Real encrypted backup and restore qualification on synthetic data only."""
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from cryptography.fernet import Fernet
import operations
import server


class ProdBackupRestoreTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.active=self.root/'active.sqlite3'
        self.archive=self.root/'dsig-prod-synthetic.dsigbak'
        self.restored=self.root/'restored.sqlite3'
        self.served=self.root/'public'
        self.served.mkdir()
        self.key=Fernet.generate_key().decode()
        env=patch.dict(os.environ,{'DSIG_BACKUP_KEY':self.key,'DSIG_ENV':'DEV'})
        env.start()
        self.addCleanup(env.stop)
        with patch.object(server,'DB',self.active):
            with closing(server.connect()) as db:
                db.execute("INSERT INTO accounts(id,username,role,key_hash) VALUES('qa','qa.example','ADMIN','synthetic-hash')")
                db.execute("INSERT INTO sessions(token_hash,account_id,expires) VALUES('synthetic-session','qa',4102444800)")
                db.execute("INSERT INTO requests(id,nom,org,email,besoin,solution,message) VALUES('qa','QA','QA','qa@example.invalid','QA','QA','synthetic-backup-marker')")
                db.commit()

    def backup(self):
        operations.encrypted_backup(self.active,self.archive,self.served)
        return hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def restore(self):
        operations.restore_isolated(self.archive,self.restored,self.active,self.served)

    def test_round_trip(self):
        before=self.backup()
        self.assertNotIn(b'synthetic-backup-marker',self.archive.read_bytes())
        self.restore()
        self.assertEqual(hashlib.sha256(self.archive.read_bytes()).hexdigest(),before)
        with closing(operations.readonly(self.restored)) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
            self.assertEqual(db.execute("SELECT message FROM requests WHERE id='qa'").fetchone(),('synthetic-backup-marker',))
            self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0],0)
        with closing(operations.readonly(self.active)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0],1)

    def test_rotation_round_trip_full_schema(self):
        self.backup()
        historic = self.archive.read_bytes()
        old = Fernet(self.key.encode())
        new = Fernet(Fernet.generate_key())
        rotated = self.root/'rotated.dsigbak'
        original = operations.decrypt(historic, old)
        operations.write_new(rotated, new.encrypt(original))
        self.assertEqual(operations.decrypt(rotated.read_bytes(), new), original)
        for archive, key in ((self.archive, old), (rotated, new)):
            destination = self.root/(archive.stem+'.sqlite3')
            operations.restore_isolated(archive,destination,self.active,self.served,key=key)
            with closing(operations.readonly(destination)) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
                self.assertEqual(db.execute("SELECT message FROM requests WHERE id='qa'").fetchone(),('synthetic-backup-marker',))
                self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0],0)
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertTrue(operations.REQUIRED_TABLES <= tables)
        for archive,key in ((self.archive,new),(rotated,old)):
            rejected = self.root/'rejected.sqlite3'
            with self.assertRaises(ValueError):
                operations.restore_isolated(archive,rejected,self.active,self.served,key=key)
            self.assertFalse(rejected.exists())
        self.assertEqual(self.archive.read_bytes(),historic)
        with closing(operations.readonly(self.active)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0],1)

    def test_wrong_key(self):
        self.backup()
        with patch.dict(os.environ,{'DSIG_BACKUP_KEY':Fernet.generate_key().decode()}):
            with self.assertRaises(ValueError):self.restore()
        self.assertFalse(self.restored.exists())

    def test_tampered_archive(self):
        self.backup()
        data=bytearray(self.archive.read_bytes())
        data[len(data)//2]^=1
        self.archive.write_bytes(data)
        with self.assertRaises(ValueError):self.restore()
        self.assertFalse(self.restored.exists())

    def test_no_overwrite_or_public_restore(self):
        self.backup()
        with self.assertRaises(FileExistsError):self.backup()
        for path in (self.active,self.served/'leak.sqlite3'):
            with self.assertRaises(ValueError):
                operations.restore_isolated(self.archive,path,self.active,self.served)
        self.restore()
        with self.assertRaises(FileExistsError):self.restore()

    def test_backup_rejects_referential_violation(self):
        with closing(sqlite3.connect(self.active)) as db:
            db.execute('PRAGMA foreign_keys=OFF')
            db.execute('CREATE TABLE qa_parent (id INTEGER PRIMARY KEY)')
            db.execute('CREATE TABLE qa_child (id INTEGER REFERENCES qa_parent(id))')
            db.execute('INSERT INTO qa_child VALUES (42)')
            db.commit()
        with self.assertRaisesRegex(ValueError, 'référentielle'):
            self.backup()
        self.assertFalse(self.archive.exists())

    def test_restore_rejects_referential_violation(self):
        with closing(sqlite3.connect(self.active)) as db:
            db.execute('PRAGMA foreign_keys=OFF')
            db.execute('CREATE TABLE qa_parent (id INTEGER PRIMARY KEY)')
            db.execute('CREATE TABLE qa_child (id INTEGER REFERENCES qa_parent(id))')
            db.execute('INSERT INTO qa_child VALUES (42)')
            db.commit()
        # Construct an authenticated but inconsistent synthetic archive.
        with tempfile.TemporaryDirectory() as folder:
            snapshot=Path(folder)/'snapshot.sqlite3'
            with closing(operations.readonly(self.active)) as source, closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
            operations.write_new(self.archive,Fernet(self.key.encode()).encrypt(snapshot.read_bytes()))
        before=self.archive.read_bytes()
        with self.assertRaisesRegex(ValueError, 'référentielle'):
            self.restore()
        self.assertFalse(self.restored.exists())
        self.assertEqual(self.archive.read_bytes(),before)
