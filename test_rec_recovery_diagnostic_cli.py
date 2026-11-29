import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from rec_recovery_diagnostic_cli import main

class RecoveryCliTests(unittest.TestCase):
    def test_nonroot_no_observation(self):
        with patch('rec_recovery_diagnostic_cli.os.geteuid',return_value=1000), patch('rec_recovery_diagnostic_cli.review') as r, redirect_stdout(StringIO()):
            self.assertEqual(main(),1)
            r.assert_not_called()
    def test_terminal_never_grants_exit_success(self):
        with patch('rec_recovery_diagnostic_cli.os.geteuid',return_value=0), patch('rec_recovery_diagnostic_cli.review',return_value={}), patch('rec_recovery_diagnostic_cli.classify',return_value={'status':'BLOCKED','diagnosis':'TERMINAL_CONSISTENT'}) as c, redirect_stdout(StringIO()):
            self.assertEqual(main(),1)
            c.assert_called_once_with({})
