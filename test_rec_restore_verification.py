import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from cryptography.fernet import Fernet

from operations import REQUIRED_TABLES, encrypted_backup
from rec_restore_verification import verify_encrypted


class RestoreVerificationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.active=self.root/'active.sqlite3'
        self.served=self.root/'public'
        self.served.mkdir()
        self.scratch=self.root/'scratch'
        self.scratch.mkdir(mode=0o700)
        self.archive=self.root/'backup.dsigbak'
        with closing(sqlite3.connect(self.active)) as db:
            for table in REQUIRED_TABLES:
                db.execute('CREATE TABLE "'+table+'" (id INTEGER PRIMARY KEY)')
            db.execute('INSERT INTO sessions VALUES (1)')
            db.commit()
        env=patch.dict(os.environ,{'DSIG_ENV':'REC','DSIG_BACKUP_KEY':Fernet.generate_key().decode()})
        env.start()
        self.addCleanup(env.stop)
        encrypted_backup(self.active,self.archive,self.served)

    def verify(self):
        return verify_encrypted(self.archive,active=self.active,served=self.served,temporary_root=self.scratch)

    def test_success_no_plaintext_output(self):
        before=self.active.read_bytes(),self.archive.read_bytes()
        report=self.verify()
        self.assertEqual(report['status'],'PASS')
        self.assertFalse(report['plaintext_output_published'])
        self.assertTrue(report['temporary_directory_cleaned'])
        self.assertEqual(list(self.scratch.iterdir()),[])
        self.assertEqual((self.active.read_bytes(),self.archive.read_bytes()),before)

    def test_bad_archive_cleaned(self):
        self.archive.write_bytes(b'invalid')
        with self.assertRaises(ValueError):
            self.verify()
        self.assertEqual(list(self.scratch.iterdir()),[])

    def test_failure_after_plaintext_created(self):
        def interrupted(source,destination,active,served):
            destination.write_bytes(b'synthetic plaintext')
            raise RuntimeError('injected failure')
        with patch('rec_restore_verification.restore_isolated',side_effect=interrupted):
            with self.assertRaises(RuntimeError):
                self.verify()
        self.assertEqual(list(self.scratch.iterdir()),[])

    def test_prod_refused(self):
        with patch.dict(os.environ,{'DSIG_ENV':'PROD'}):
            with self.assertRaises(ValueError):
                self.verify()
        self.assertEqual(list(self.scratch.iterdir()),[])

    def test_active_as_source_refused(self):
        with self.assertRaises(ValueError):
            verify_encrypted(self.active,active=self.active,served=self.served,temporary_root=self.scratch)

    def test_public_source_refused(self):
        self.archive.rename(self.served/'backup.dsigbak')
        with self.assertRaises(ValueError):
            verify_encrypted(self.served/'backup.dsigbak',active=self.active,served=self.served,temporary_root=self.scratch)

    def test_unrelated_file_preserved(self):
        sentinel=self.scratch/'unrelated.sqlite3'
        sentinel.write_bytes(b'keep')
        self.verify()
        self.assertEqual(list(self.scratch.iterdir()),[sentinel])
        self.assertEqual(sentinel.read_bytes(),b'keep')
