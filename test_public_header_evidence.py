import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("headers", Path(__file__).parent / "scripts/public-header-evidence.py")
headers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(headers)

class PublicHeaderEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.headers = dict(headers.EXPECTED)
        self.headers["content-security-policy"] = "default-src 'self'; object-src 'none'; frame-ancestors 'none'"

    def test_pass(self):
        report = headers.evaluate(self.headers)
        self.assertEqual(report["status"], "PASS")
        self.assertFalse(report["production_authorized"])

    def test_missing_header(self):
        del self.headers["x-frame-options"]
        self.assertEqual(headers.evaluate(self.headers)["status"], "FAIL")

    def test_unsafe_policy(self):
        self.headers["content-security-policy"] = "object-src *; frame-ancestors 'self'"
        self.assertEqual(headers.evaluate(self.headers)["status"], "FAIL")
