import io
import os
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr

import server
import rec_restore_verification


class VerifyBackupCliTests(unittest.TestCase):
    def invoke(self,args,mode='REC'):
        with patch.dict(os.environ,{'DSIG_ENV':mode}), patch('sys.argv',['server.py']+args), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return server.main()

    def test_verify_dispatch(self):
        with patch.object(rec_restore_verification,'verify_encrypted',return_value={'status':'PASS'}) as verify, patch.object(server,'connect') as connect:
            self.invoke(['--verify-encrypted-backup','synthetic.dsigbak'])
            verify.assert_called_once_with('synthetic.dsigbak',active=server.DB,served=server.ROOT/'dist')
            connect.assert_not_called()

    def test_conflicting_operation(self):
        with patch.object(rec_restore_verification,'verify_encrypted') as verify:
            with self.assertRaises(SystemExit):
                self.invoke(['--verify-encrypted-backup','synthetic.dsigbak','--check-db'])
            verify.assert_not_called()

    def test_apply_refused(self):
        with patch.object(rec_restore_verification,'verify_encrypted') as verify:
            with self.assertRaises(SystemExit):
                self.invoke(['--verify-encrypted-backup','synthetic.dsigbak','--apply'])
            verify.assert_not_called()

    def test_dev_refused(self):
        with patch.object(rec_restore_verification,'verify_encrypted') as verify:
            with self.assertRaises(SystemExit):
                self.invoke(['--verify-encrypted-backup','synthetic.dsigbak'],'DEV')
            verify.assert_not_called()

    def test_prod_refused(self):
        with patch.object(rec_restore_verification,'verify_encrypted') as verify:
            with self.assertRaises(SystemExit):
                self.invoke(['--verify-encrypted-backup','synthetic.dsigbak'],'PROD')
            verify.assert_not_called()

    def test_failure_redacted(self):
        with patch.object(rec_restore_verification,'verify_encrypted',side_effect=ValueError('synthetic-secret')):
            with self.assertRaises(SystemExit) as error:
                self.invoke(['--verify-encrypted-backup','synthetic.dsigbak'])
            self.assertNotIn('synthetic-secret',str(error.exception))

    def test_legacy_restore_preserved(self):
        with patch.object(server.operations,'restore_isolated') as restore:
            self.invoke(['--restore-isolated','synthetic.dsigbak','copy.sqlite3'])
            restore.assert_called_once_with('synthetic.dsigbak','copy.sqlite3',server.DB,server.ROOT/'dist')
