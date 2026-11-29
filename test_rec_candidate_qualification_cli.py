import unittest
from contextlib import redirect_stdout,redirect_stderr
from io import StringIO
from unittest.mock import patch
from rec_candidate_qualification_cli import main

class CandidateCliTests(unittest.TestCase):
    def test_nonroot_no_docker(self):
        with patch('rec_candidate_qualification_cli.os.geteuid',return_value=1000), patch('rec_candidate_qualification_cli.qualify') as q, redirect_stdout(StringIO()):
            self.assertEqual(main(['--expected-head','a'*64]),1)
            q.assert_not_called()
    def test_invalid_head(self):
        with patch('rec_candidate_qualification_cli.qualify') as q, redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            main(['--expected-head','bad'])
        q.assert_not_called()
    def test_root_dispatch(self):
        with patch('rec_candidate_qualification_cli.os.geteuid',return_value=0), patch('rec_candidate_qualification_cli.qualify',return_value={'status':'PASS'}) as q, redirect_stdout(StringIO()):
            self.assertEqual(main(['--expected-head','a'*64]),0)
        self.assertEqual(q.call_args.kwargs['expected_head'],'a'*64)
