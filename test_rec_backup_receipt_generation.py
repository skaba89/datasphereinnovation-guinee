import os
import sqlite3
import tempfile
import unittest
import hashlib
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from cryptography.fernet import Fernet

from operations import REQUIRED_TABLES,encrypted_backup
from rec_transaction_journal import Journal
from rec_backup_receipt_generation import generate


class ReceiptGenerationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.active=self.root/'active.sqlite3'
        self.served=self.root/'public'
        self.served.mkdir()
        self.archive=self.root/'archive.dsigbak'
        with closing(sqlite3.connect(self.active)) as db:
            for table in REQUIRED_TABLES:
                db.execute('CREATE TABLE "'+table+'" (id INTEGER PRIMARY KEY)')
            db.commit()
        env=patch.dict(os.environ,{'DSIG_ENV':'REC','DSIG_BACKUP_KEY':Fernet.generate_key().decode()})
        env.start()
        self.addCleanup(env.stop)
        encrypted_backup(self.active,self.archive,self.served)
        journal_dir=self.root/'journal'
        journal_dir.mkdir(mode=0o700)
        with Journal(journal_dir,os.getuid()) as journal:
            self.record=journal.prepare('a'*40,'b'*40,'c'*64)

    def generate(self):
        return generate(self.record,self.archive,active=self.active,served=self.served,
                        image_id='sha256:'+'d'*64,container_id='e'*64,
                        started_at='synthetic-start',owner=os.getuid())

    def test_verified_receipt(self):
        before=self.active.read_bytes(),self.archive.read_bytes()
        result=self.generate()
        self.assertEqual(result['status'],'PASS')
        self.assertEqual(result['receipt']['archive_sha256'],hashlib.sha256(before[1]).hexdigest())
        self.assertEqual(result['receipt']['transaction_id'],self.record['transaction_id'])
        self.assertFalse(result['source_generation_authenticated'])
        self.assertFalse(result['activation_authorized'])
        self.assertEqual((self.active.read_bytes(),self.archive.read_bytes()),before)

    def test_corrupt_archive(self):
        self.archive.write_bytes(b'invalid')
        with self.assertRaises(ValueError):
            self.generate()

    def test_wrong_key(self):
        with patch.dict(os.environ,{'DSIG_BACKUP_KEY':Fernet.generate_key().decode()}):
            with self.assertRaises(ValueError):
                self.generate()

    def test_permissions(self):
        self.archive.chmod(0o644)
        with self.assertRaises(ValueError):
            self.generate()

    def test_symlink(self):
        other=self.root/'other.dsigbak'
        self.archive.rename(other)
        self.archive.symlink_to(other)
        with self.assertRaises(OSError):
            self.generate()

    def test_hardlink(self):
        os.link(self.archive,self.root/'other.dsigbak')
        with self.assertRaises(ValueError):
            self.generate()

    def test_archive_changed_during_verification(self):
        from rec_restore_verification import verify_encrypted
        def changed(*args,**kwargs):
            result=verify_encrypted(*args,**kwargs)
            self.archive.write_bytes(b'changed')
            return result
        with patch('rec_backup_receipt_generation.verify_encrypted',side_effect=changed):
            with self.assertRaises(ValueError):
                self.generate()

    def test_prod_refused(self):
        with patch.dict(os.environ,{'DSIG_ENV':'PROD'}):
            with self.assertRaises(ValueError):
                self.generate()
