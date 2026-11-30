import subprocess
import unittest
from unittest.mock import patch
from rec_operational_http_readiness import review,probe

class ProbeFailureTests(unittest.TestCase):
    def test_docker_failure(self):
        with patch('rec_operational_http_readiness.generation',side_effect=subprocess.CalledProcessError(1,['docker'])):
            self.assertEqual(review({},expected_generation_sha256='a'*64)['status'],'BLOCKED')
    def test_unknown_path(self):
        with patch('rec_operational_http_readiness.http.client.HTTPConnection') as connect:
            with self.assertRaises(ValueError):
                probe('/other')
            connect.assert_not_called()
